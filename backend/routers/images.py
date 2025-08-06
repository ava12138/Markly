from __future__ import annotations

"""backend.routers.images
图片路径与信息查询接口。
"""

from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query, Body
from pydantic import BaseModel
from db import exam_exists, list_images_by_exam, get_unrecognized_images
from core.image_manager import ImageManager
from backend.schemas import ImagesResponse, ImageInfo

router = APIRouter(
    prefix="/images",
    tags=["图片"],
)

class AssignImageRequest(BaseModel):
    exam_id: str
    student_id: int
    question_id: int
    is_original: bool = False

class ImagePathResponse(BaseModel):
    path: Optional[str]

@router.post("/assign-image", response_model=ImagePathResponse, summary="为指定题目分配图片路径")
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
        return ImagePathResponse(path=str(path) if path else None)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/unrecognized/{exam_id}", response_model=ImagesResponse, summary="列出指定考试的未识别图片记录")
async def list_unrecognized_images_for_exam(exam_id: str) -> ImagesResponse:
    """根据考试 ID 返回所有未识别图片记录。

    Args:
        exam_id: 考试/试卷 ID。
    """
    if not exam_exists(exam_id):
        raise HTTPException(status_code=404, detail=f"考试 {exam_id} 未找到")

    rows = get_unrecognized_images(exam_id)
    images: List[ImageInfo] = [ImageInfo(**row) for row in rows]
    return ImagesResponse(exam_id=exam_id, images=images)

@router.get("/{exam_id}", response_model=ImagesResponse, summary="列出指定考试的全部图片记录")
async def list_images_for_exam(exam_id: str) -> ImagesResponse:
    """根据考试 ID 返回所有图片记录。

    Args:
        exam_id: 考试/试卷 ID。
    """
    if not exam_exists(exam_id):
        raise HTTPException(status_code=404, detail=f"考试 {exam_id} 未找到")

    rows = list_images_by_exam(exam_id)
    images: List[ImageInfo] = [ImageInfo(**row) for row in rows]
    return ImagesResponse(exam_id=exam_id, images=images)  