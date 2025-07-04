from __future__ import annotations

from typing import List

from fastapi import APIRouter, HTTPException, Body

from ..schemas import StudentResultsResponse, QuestionResult
from core.db.result_repo import (
    get_ocr_results_for_student,
    get_grade_result,
    upsert_ocr_result,
)
from core.schemas import OcrResult

router = APIRouter()


@router.get("/{exam_id}/{student_id}", response_model=StudentResultsResponse, summary="查询学生所有题目的结果")
async def get_student_results(exam_id: str, student_id: int):
    ocr_rows = get_ocr_results_for_student(exam_id, student_id)
    # grade 需要逐条取
    results: List[QuestionResult] = []
    for r in ocr_rows:
        grade = get_grade_result(exam_id, student_id, r.question_id)
        results.append(
            QuestionResult(
                question_id=r.question_id,
                recognized_text=r.recognized_text,
                score=grade.score if grade else None,
                grader_comment=grade.grader_comment if grade else None,
            )
        )
    return StudentResultsResponse(exam_id=exam_id, student_id=student_id, results=results)


@router.patch("/ocr/{exam_id}/{student_id}/{question_id}", summary="修订 OCR 文本")
async def patch_ocr_text(
    exam_id: str,
    student_id: int,
    question_id: int,
    recognized_text: str = Body(..., embed=True, description="修订后的文本"),
):
    try:
        upsert_ocr_result(OcrResult(
            exam_id=exam_id,
            student_id=student_id,
            question_id=question_id,
            recognized_text=recognized_text,
        ))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"写入失败: {exc}")
    return {"ok": True} 