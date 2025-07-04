from __future__ import annotations

"""backend.routers.images
图片路径与信息查询接口。
"""

from typing import List

from fastapi import APIRouter, HTTPException, Query

from core.db.exam_repo import exam_exists
from core.db.image_repo import (
    list_images_by_exam,
    list_images_by_student,
)
from ..schemas import ImageInfo, ImagesResponse

router = APIRouter()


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


@router.get("/{exam_id}/{student_id}", response_model=ImagesResponse, summary="列出学生所有图片记录，可选 question_id 过滤")
async def list_images_for_student(
    exam_id: str,
    student_id: int,
    question_id: int | None = Query(None, description="可选，题目 ID 过滤"),
) -> ImagesResponse:
    """根据考试 ID 与学生 ID 返回图片列表，可选题号过滤。"""
    if not exam_exists(exam_id):
        raise HTTPException(status_code=404, detail=f"考试 {exam_id} 未找到")

    # 一次取该学生全部图片，再按题号过滤（内存操作）
    rows = list_images_by_student(exam_id, student_id)
    if question_id is not None:
        rows = [r for r in rows if r.get("question_id") == question_id]

    images: List[ImageInfo] = [ImageInfo(**r) for r in rows]
    return ImagesResponse(exam_id=exam_id, images=images) 