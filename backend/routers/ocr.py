from __future__ import annotations

import logging
from io import BytesIO

from fastapi import APIRouter, Form, HTTPException
from PIL import Image

logger = logging.getLogger(__name__)  # 添加logger

from core.ocr import perform_ocr
from utils.image_utils import base64_to_bytes
from schemas import OcrResult
from db import upsert_ocr_result
from backend.schemas import OCRResponse, OCRRequest, UpsertOcrRequest

router = APIRouter(
    prefix="/ocr",
    tags=["OCR识别"],
)

@router.post("/", response_model=OCRResponse, summary="单张图片 OCR 识别")
async def ocr_recognize(req: OCRRequest):
    """
    使用统一的OCRRequest模型处理OCR识别请求。
    保持与Grade接口一致的设计模式。
    """
    # 解码 base64 -> bytes
    try:
        img_bytes = base64_to_bytes(req.image_b64)
        image = Image.open(BytesIO(img_bytes))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"无法解析图片: {exc}")

    internal_mode = "local" if req.mode == "remote" else req.mode
    text = perform_ocr(image, internal_mode, question_type=req.question_type)
    return OCRResponse(text=text)

@router.put("/", response_model=OCRResponse, summary="保存OCR结果")
async def upsert_ocr_result_endpoint(req: UpsertOcrRequest):
    """
    接收OCR识别结果并写入数据库。
    这个接口专门用于初始识别后的数据持久化。
    """
    result = OcrResult(
        exam_id=req.exam_id,
        student_id=req.student_id,
        question_id=req.question_id,
        recognized_text=req.text,
    )
    try:
        upsert_ocr_result(result)
    except Exception as exc:
        router.logger.error("写入 OCR 结果失败: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"写入 OCR 结果失败: {exc}")
    return OCRResponse(text=req.text)
