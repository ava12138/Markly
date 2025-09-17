from __future__ import annotations
from typing import Dict, List
from fastapi import APIRouter

from core.ocr import RECOGNIZER_MAP
from core.graders import GRADER_MAP
from backend.schemas import BaseResponse, create_data_response

router = APIRouter(
    prefix="/config",
    tags=["配置"],
)

@router.get("/modes", response_model=BaseResponse, summary="获取可用的OCR和Grader模式")
async def get_available_modes():
    """
    返回系统中注册的所有可用的OCR识别器和评分器模式。
    """
    return create_data_response({
        "ocr_modes": list(RECOGNIZER_MAP.keys()),
        "grader_modes": list(GRADER_MAP.keys()),
    }) 