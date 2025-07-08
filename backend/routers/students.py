from __future__ import annotations

"""backend.routers.students
提供按考试列出学生的接口。
"""

from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query

from core.db.exam_repo import exam_exists
from core.db.student_repo import list_students, get_student_by_id
from ..schemas import StudentInfo, StudentsResponse

router = APIRouter()


@router.get("/{exam_id}", response_model=StudentsResponse, summary="列出指定考试的学生列表")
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
        raise HTTPException(status_code=404, detail=f"考试 {exam_id} 未找到")

    student_rows = list_students(exam_id=exam_id, limit=limit)
    students: List[StudentInfo] = [
        StudentInfo(id=row["id"], secret_code=row["secret_code"], total_score=row["total_score"])
        for row in student_rows
    ]
    return StudentsResponse(exam_id=exam_id, students=students)


@router.get("/info/{student_id}", response_model=StudentInfo, summary="获取学生信息")
async def get_student_info(student_id: int) -> StudentInfo:
    """获取单个学生的基本信息"""
    student = get_student_by_id(student_id)
    if not student:
        raise HTTPException(status_code=404, detail=f"学生 {student_id} 未找到")
    
    return StudentInfo(
        id=student["id"],
        secret_code=student["secret_code"],
        total_score=student["total_score"]
    ) 