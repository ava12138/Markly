from __future__ import annotations

import logging as logger
import os
from contextlib import asynccontextmanager
from typing import Dict, Any, List
from io import BytesIO

from fastapi import FastAPI
from pydantic import BaseModel
from PIL import Image

from core.ocr import perform_ocr, perform_ocr_batch
from core.ocr.providers.local_service.service import get_ocr_service
from core.image_manager import ImageManager
from db import get_unrecognized_images


class ByIdsRequest(BaseModel):
    exam_id: str
    student_id: int
    question_id: int
    question_type: str | None = None


class BatchByExamRequest(BaseModel):
    exam_id: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动本地 OCR 服务（单例）
    if os.getenv("ENABLE_LOCAL_GPU", "true").lower() == "true":
        get_ocr_service()
    yield
    # 关闭 OCR 服务
    try:
        if os.getenv("ENABLE_LOCAL_GPU", "true").lower() == "true":
            service = get_ocr_service()
            service.stop_service()
            logger.info("OCR 微服务：OCR 服务已停止")
    except Exception as e:
        logger.error(f"OCR 微服务关闭清理失败: {e}")


app = FastAPI(title="OCR 微服务", version="1.0.0", lifespan=lifespan)


def _data_response(data: Dict[str, Any]) -> Dict[str, Any]:
    return {"code": 0, "message": "ok", "data": data}


def _error_response(message: str, code: int = 1) -> Dict[str, Any]:
    return {"code": code, "message": message, "data": None}


@app.post("/ocr/by_ids")
async def ocr_by_ids(req: ByIdsRequest) -> Dict[str, Any]:
    try:
        image_path = ImageManager.assign_image_to_question(req.exam_id, req.student_id, req.question_id)
        if not image_path or not image_path.exists():
            return _error_response("无法找到对应的图片文件", 404)
        image = Image.open(image_path)
        text = perform_ocr(image, "local", question_type=req.question_type)
        return _data_response({"text": text})
    except Exception as exc:
        logger.error(f"OCR by_ids 失败: {exc}")
        return _error_response(f"OCR 失败: {exc}")


@app.post("/ocr/batch_by_exam")
async def ocr_batch_by_exam(req: BatchByExamRequest) -> Dict[str, Any]:
    try:
        items = get_unrecognized_images(req.exam_id)
        if not items:
            return _data_response({"results": []})

        images: List[Image.Image] = []
        question_types: List[str | None] = []
        meta: List[Dict[str, Any]] = []

        for item in items:
            image_path = item.get("full_path")
            if not image_path:
                continue
            try:
                with open(image_path, "rb") as f:
                    img_bytes = f.read()
                image = Image.open(BytesIO(img_bytes))
                images.append(image)
                question_types.append(item.get("question_type"))
                meta.append({
                    "student_id": item.get("student_id"),
                    "question_id": item.get("question_id"),
                })
            except Exception:
                # 跳过损坏图片
                continue

        if not images:
            return _data_response({"results": []})

        texts = perform_ocr_batch(images, "local", question_types=question_types)

        results: List[Dict[str, Any]] = []
        for t, m in zip(texts, meta):
            results.append({
                "student_id": m["student_id"],
                "question_id": m["question_id"],
                "recognized_text": t,
            })
        return _data_response({"results": results})
    except Exception as exc:
        logger.error(f"OCR batch_by_exam 失败: {exc}")
        return _error_response(f"OCR 批量失败: {exc}")


