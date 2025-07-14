from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Body

from schemas import OcrResult
from db import (
    get_ocr_results_for_student,
    get_grade_result,
    upsert_ocr_result,
    get_result,
)
from backend.schemas import StudentResultsResponse, QuestionResult

router = APIRouter(
    prefix="/results",
    tags=["识别与评分结果"],
)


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


@router.get("/ocr/{exam_id}/{student_id}/{question_id}", summary="获取单个OCR结果")
async def get_ocr_result(exam_id: str, student_id: int, question_id: int):
    """
    获取单个题目的OCR识别结果
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
        question_id: 题目ID
    """
    result = get_result(exam_id, student_id, question_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"未找到OCR结果")
    
    return {
        "exam_id": exam_id,
        "student_id": student_id,
        "question_id": question_id,
        "recognized_text": result.get("recognized_text"),
        "score": result.get("score"),
        "grader_comment": result.get("grader_comment"),
        "created_at": result.get("created_at"),
        "updated_at": result.get("updated_at")
    }


@router.get("/grade/{exam_id}/{student_id}/{question_id}", summary="获取单个评分结果")
async def get_grade_result_endpoint(exam_id: str, student_id: int, question_id: int):
    """
    获取单个题目的评分结果
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
        question_id: 题目ID
    """
    result = get_result(exam_id, student_id, question_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"未找到评分结果")
    
    return {
        "exam_id": exam_id,
        "student_id": student_id,
        "question_id": question_id,
        "score": result.get("score"),
        "grader_comment": result.get("grader_comment"),
        "created_at": result.get("created_at"),
        "updated_at": result.get("updated_at")
    }


@router.patch("/ocr/{exam_id}/{student_id}/{question_id}", summary="修订 OCR 文本")
async def patch_ocr_text(
    exam_id: str,
    student_id: int,
    question_id: int,
    data: dict = Body(..., description="包含修订文本和用户ID的数据"),
):
    """
    修订OCR文本并记录操作历史
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
        question_id: 题目ID
        data: 包含recognized_text和可选user_id的字典
    """
    try:
        recognized_text = data.get("recognized_text")
        user_id = data.get("user_id")
        
        if not recognized_text:
            raise HTTPException(status_code=400, detail="缺少recognized_text参数")
        
        upsert_ocr_result(
            OcrResult(
                exam_id=exam_id,
                student_id=student_id,
                question_id=question_id,
                recognized_text=recognized_text,
            ),
            user_id=user_id
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"写入失败: {exc}")
    return {"ok": True} 