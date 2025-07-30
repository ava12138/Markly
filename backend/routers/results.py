from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Body

from schemas import OcrResult, GradeResult
from db import (
    upsert_ocr_result,
    upsert_grade_result,
    get_result,
    get_result_for_student, 
    record_grading_operation,
    get_ungraded_results,
    get_manual_score_for_student_question,
)

router = APIRouter(
    prefix="/results",
    tags=["识别与评分结果"],
)

@router.get("/{exam_id}/{student_id}/{question_id}", summary="获取学生单个题目结果")
async def get_student_single_result(exam_id: str, student_id: int, question_id: int):
    """
    获取单个题目的识别与评分结果
    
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

@router.get("/{exam_id}/{student_id}", summary="获取学生所有题目结果")
async def get_student_results(exam_id: str, student_id: int):
    """
    获取学生所有题目的识别与评分结果
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
    """
    result = get_result_for_student(exam_id, student_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"未找到OCR结果")
    return {
        "exam_id": exam_id,
        "student_id": student_id,
        "results": result
    }

@router.patch("/ocr/{exam_id}/{student_id}/{question_id}", summary="修订 OCR 文本并记录历史")
async def update_ocr_text_with_history(
    exam_id: str,
    student_id: int,
    question_id: int,
    data: dict = Body(..., description="包含修订文本和用户ID的数据"),
):
    """
    修订OCR文本并记录操作历史
    
    此函数用于人工修订OCR识别结果，会同时更新数据库并记录详细的操作历史。
    与批量识别的ocr接口不同，此接口专门用于人工干预场景。
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
        question_id: 题目ID
        data: 包含recognized_text和user_id的字典
    
    Returns:
        操作成功的确认信息
    """
    try:
        recognized_text = data.get("recognized_text")
        user_id = data.get("user_id")
        
        if not recognized_text:
            raise HTTPException(status_code=400, detail="缺少recognized_text参数")
        
        if not user_id:
            raise HTTPException(status_code=400, detail="缺少user_id参数，无法记录操作历史")
        
        # 1. 获取旧值用于历史记录
        old_result = get_result(exam_id, student_id, question_id)
        old_text = old_result.get("recognized_text") if old_result else None
        
        # 2. 更新OCR结果
        upsert_ocr_result(
            OcrResult(
                exam_id=exam_id,
                student_id=student_id,
                question_id=question_id,
                recognized_text=recognized_text,
            ),
            user_id=user_id
        )
        
        # 3. 记录操作历史
        record_grading_operation(
            exam_id=exam_id,
            student_id=student_id,
            question_id=question_id,
            user_id=user_id,
            operation_type="ocr_edit",
            old_value=old_text,
            new_value=recognized_text,
            old_score=None,
            new_score=None
        )
        
        return {
            "ok": True,
            "message": "OCR文本修订成功，操作历史已记录",
            "old_text": old_text,
            "new_text": recognized_text
        }
        
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"修订OCR文本失败: {exc}")


@router.patch("/grade/{exam_id}/{student_id}/{question_id}", summary="修订评分结果并记录历史")
async def update_grade_result_with_history(
    exam_id: str,
    student_id: int,
    question_id: int,
    data: dict = Body(..., description="包含评分结果和用户ID的数据"),
):
    """
    修订评分结果并记录操作历史
    
    此函数用于人工修订评分结果，会同时更新数据库并记录详细的操作历史。
    与自动评分接口不同，此接口专门用于人工干预场景。
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
        question_id: 题目ID
        data: 包含score、grader_comment和user_id的字典
    
    Returns:
        操作成功的确认信息
    """
    try:
        score = data.get("score")
        grader_comment = data.get("grader_comment")
        user_id = data.get("user_id")
        
        if score is None:
            raise HTTPException(status_code=400, detail="缺少score参数")
        
        if not user_id:
            raise HTTPException(status_code=400, detail="缺少user_id参数，无法记录操作历史")
        
        # 1. 获取旧值用于历史记录
        old_result = get_result(exam_id, student_id, question_id)
        old_score = old_result.get("score") if old_result else None
        old_comment = old_result.get("grader_comment") if old_result else None
        
        # 2. 更新评分结果
        upsert_grade_result(
            GradeResult(
                exam_id=exam_id,
                student_id=student_id,
                question_id=question_id,
                score=float(score),
                grader_comment=grader_comment,
            ),
            user_id=user_id
        )
        
        # 3. 记录操作历史
        record_grading_operation(
            exam_id=exam_id,
            student_id=student_id,
            question_id=question_id,
            user_id=user_id,
            operation_type="manual_grade",
            old_value=old_comment,
            new_value=grader_comment,
            old_score=old_score,
            new_score=float(score)
        )
        
        return {
            "ok": True,
            "message": "评分结果修订成功，操作历史已记录",
            "old_score": old_score,
            "new_score": float(score),
            "old_comment": old_comment,
            "new_comment": grader_comment
        }
        
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"修订评分结果失败: {exc}") 
    
@router.get("/ungraded/{exam_id}", summary="获取未评分结果")
async def get_ungraded_results_endpoint(exam_id: str):
    results = get_ungraded_results(exam_id)
    return results

@router.get("/manual-score/{exam_id}/{secret_code}/{question_id}", summary="获取学生题目人工分数")
async def get_student_manual_score(exam_id: str, secret_code: str, question_id: int):
    """
    获取指定学生指定题目的人工分数
    
    Args:
        exam_id: 考试ID
        secret_code: 学生密号
        question_id: 题目ID
    """
    manual_score = get_manual_score_for_student_question(exam_id, secret_code, question_id)
    return {
        "exam_id": exam_id,
        "secret_code": secret_code,
        "question_id": question_id,
        "manual_score": manual_score
    }

