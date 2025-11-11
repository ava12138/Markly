from __future__ import annotations

"""backend.routers.images
图片路径与信息查询接口。
"""

from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query, Body
from pydantic import BaseModel
from db import exam_exists, list_images_by_exam, get_unrecognized_images
from core.image_manager import ImageManager
from backend.schemas import ImagesResponse, ImageInfo, BaseResponse, create_data_response, create_error_response_pydantic
from backend.error_codes import ErrorCodes
import logging
import os

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/images",
    tags=["图片"],
)

# 加载环境变量并规范化本地图片根路径
from dotenv import load_dotenv
load_dotenv()
LOCAL_IMAGE_ROOT = os.getenv("LOCAL_IMAGE_ROOT", "/data/lzx/images").rstrip("/")

class AssignImageRequest(BaseModel):
    exam_id: str
    student_id: int
    question_id: int
    is_original: bool = False

class ImagePathResponse(BaseModel):
    path: Optional[str]

@router.post("/assign-image", response_model=BaseResponse, summary="为指定题目分配图片路径")
async def assign_image_to_question_endpoint(request: AssignImageRequest):
    """
    根据考试ID、学生ID和题目ID，获取分配给该题目的单个图片绝对路径。
    """
    try:
        path = ImageManager.assign_image_to_question(
            exam_id=request.exam_id,
            student_id=request.student_id,
            question_id=request.question_id,
            is_original=request.is_original
        )
        import os
        # 如果path为None，说明学生不存在或图片不存在，这是业务逻辑错误
        if path is None:
            logger.error(f"图片分配失败: exam_id={request.exam_id}, student_id={request.student_id}, question_id={request.question_id}")
            return create_error_response_pydantic(
                ErrorCodes.STUDENT_NOT_FOUND,
                "学生不存在或图片不存在"
            )
        img_url = str(path).replace(LOCAL_IMAGE_ROOT, "/static", 1) if path and path.exists() else None
        img_base = os.getenv("FASTAPI_BASE", "http://localhost:8088")
        if img_url:
            img_url = f"{img_base}{img_url}"
        return create_data_response({"url": img_url})
    except Exception as e:
        logger.error(f"为指定题目分配图片路径失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"文件操作失败: {str(e)}")
