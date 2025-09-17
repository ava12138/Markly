from __future__ import annotations

"""backend.routers.students
提供按考试列出学生的接口。
"""

import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, Depends

from db import (
    exam_exists,
    list_students,
    get_student_by_id,
    get_student_completion_status,
    calculate_and_update_student_total_score,
)
from backend.deps import require_authenticated_user
from backend.schemas import (
    StudentInfo,
    StudentsResponse,
    BaseResponse,
    create_data_response,
    create_error_response_pydantic
)
from backend.error_codes import ErrorCodes
from schemas import User
logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/students",
    tags=["学生"],
)


@router.get("/display/{exam_id}", response_model=BaseResponse, summary="获取用于UI展示的首个学生")
async def get_display_student(exam_id: str) -> StudentInfo:
    """
    获取用于UI展示的第一个学生信息。
    "第一个"是按 'id' 排序的第一个学生，以确保每次展示一致。
    """
    if not exam_exists(exam_id):
        logger.error(f"考试 {exam_id} 不存在")
        return create_error_response_pydantic(ErrorCodes.EXAM_NOT_FOUND)
        
    students = list_students(exam_id=exam_id, limit=1, sort_by="id", order="asc")
    if not students:
        logger.error(f"考试 {exam_id} 未找到学生记录")
        return create_error_response_pydantic(ErrorCodes.STUDENT_NO_RECORDS)
    
    student = students[0]
    student_info = StudentInfo(**student)
    return create_data_response(student_info.model_dump())


@router.get("/{exam_id}", response_model=BaseResponse, summary="列出指定考试的学生列表")
async def list_students_for_exam(
    exam_id: str,
    limit: Optional[int] = Query(None, le=1000, description="可选，限制返回学生数量"),
) -> StudentsResponse:
    """根据考试 ID 获取学生概要信息列表。

    Args:
        exam_id: 考试/试卷 ID
        limit:   (可选) 最多返回多少条记录。
    """
    if not exam_exists(exam_id):
        logger.error(f"考试 {exam_id} 不存在")
        return create_error_response_pydantic(ErrorCodes.EXAM_NOT_FOUND)

    student_rows = list_students(exam_id=exam_id, limit=limit)
    students: List[StudentInfo] = [
        StudentInfo(id=row["id"], secret_code=row["secret_code"], total_score=row["total_score"])
        for row in student_rows
    ]
    return create_data_response({
        "exam_id": exam_id,
        "students": [student.model_dump() for student in students]
    })


@router.get("/info/{student_id}", response_model=BaseResponse, summary="获取学生信息")
async def get_student_info(student_id: int) -> StudentInfo:
    """获取单个学生的基本信息"""
    student = get_student_by_id(student_id)
    if not student:
        logger.error(f"学生 {student_id} 不存在")
        return create_error_response_pydantic(ErrorCodes.STUDENT_NOT_FOUND)
    
    student_info = StudentInfo(
        id=student["id"],
        secret_code=student["secret_code"],
        total_score=student["total_score"]
    )
    return create_data_response(student_info.model_dump())


@router.get("/completion-status/{exam_id}/{student_id}", response_model=BaseResponse, summary="获取学生完成状态")
async def get_student_completion_status(
    exam_id: str,
    student_id: int,
    current_user: User = Depends(require_authenticated_user)
):
    """获取学生的OCR和评分完成状态"""
    try:
        # 验证学生是否存在
        student = get_student_by_id(student_id)
        if not student:
            logger.error(f"学生 {student_id} 不存在")
            return create_error_response_pydantic(ErrorCodes.STUDENT_NOT_FOUND)
        
        # 获取完成状态
        status_data = get_student_completion_status(exam_id, student_id)
        
        return create_data_response({
            "success": True,
            "status": status_data,
            "message": "成功获取学生完成状态"
        })
    
    except Exception as e:
        logger.error(f"获取学生完成状态失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取状态失败: {str(e)}")
    
@router.post("/update-score/{exam_id}/{student_id}", response_model=BaseResponse, summary="更新学生总分")
async def update_student_total_score(exam_id: str, student_id: int):
    """更新学生总分"""
    try:
        count = calculate_and_update_student_total_score(exam_id, student_id)
        logger.info(f"已更新学生{student_id}的总分{count}")
        return create_data_response({"message": f"已更新学生{student_id}的总分{count}"})
    except Exception as e:
        logger.error(f"更新学生总分时出错: {e}", exc_info=True)
        return create_error_response_pydantic(
            ErrorCodes.STUDENT_UPDATE_FAILED,
            f"更新总分失败: {str(e)}"
        ) 