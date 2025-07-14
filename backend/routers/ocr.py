from __future__ import annotations

import logging
from io import BytesIO
from typing import Annotated
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException
from PIL import Image

logger = logging.getLogger(__name__)  # 添加logger

from core.ocr import perform_ocr
from utils.image_utils import base64_to_bytes
from schemas import OcrResult
from db import upsert_ocr_result
from backend.schemas import OCRResponse

router = APIRouter(
    prefix="/ocr",
    tags=["OCR识别"],
)


@router.post("/", response_model=OCRResponse, summary="单张图片 OCR 识别")
async def ocr_recognize(
    exam_id: Annotated[str, Form(description="考试 ID")],
    student_id: Annotated[int, Form(description="学生 ID")],
    question_id: Annotated[int, Form(description="题目 ID")],
    image_b64: Annotated[str, Form(description="图片 Base64 字符串，不含 data 前缀")],
    mode: Annotated[str, Form(description="OCR 模式")] = "local",
    question_type: Annotated[str | None, Form(description="题目类型")] = None,
):
    # 解码 base64 -> bytes
    try:
        img_bytes = base64_to_bytes(image_b64)
        image = Image.open(BytesIO(img_bytes))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"无法解析图片: {exc}")

    # 前端 "remote" 代表"调用后端 FastAPI"，后端内部则应使用本地 GPU 识别器，
    # 避免 FastAPIRemoteRecognizer 再次回调自身导致死循环。
    internal_mode = "local" if mode == "remote" else mode
    text = perform_ocr(image, internal_mode, question_type=question_type)

    result = OcrResult(
        exam_id=exam_id,
        student_id=student_id,
        question_id=question_id,
        recognized_text=text,
    )
    try:
        upsert_ocr_result(result)
    except Exception as exc:
        router.logger.error("写入 OCR 结果失败: %s", exc, exc_info=True)

    return OCRResponse(text=text)
