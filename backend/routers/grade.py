from __future__ import annotations

from fastapi import APIRouter, HTTPException
from typing import List

from db import upsert_grade_result, get_exam_paper, get_ungraded_results, batch_update_students_total_score
from backend.schemas import (
    GradeResponse, GradeItem, GradeRequest, UpsertGradeRequest,
    BatchGradeUngradedRequest, BatchGradeUngradedResponse
)
from core.graders import perform_grade
from schemas import GradeResult
import logging

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/grade",
    tags=["智能评分"],
)

@router.post("/", response_model=GradeResponse, summary="单次阅卷")
async def grade_questions(req: GradeRequest):
    paper = get_exam_paper(req.exam_id)
    if not paper:
        raise HTTPException(status_code=404, detail=f"试卷 {req.exam_id} 不存在")

    qid_map = {q.id: q for q in paper.questions}
    questions, answers = [], []
    for item in req.answers:
        q = qid_map.get(item.question_id)
        if not q:
            raise HTTPException(status_code=400, detail=f"题目 {item.question_id} 不属于试卷 {req.exam_id}")
        questions.append(q)
        answers.append(item.answer_text)

    try:
        grade_results = perform_grade(questions, answers, req.mode)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"评分失败: {exc}")

    resp_items: List[GradeItem] = []
    for gr in grade_results:
        resp_items.append(GradeItem(question_id=gr.question_id, score=gr.score, grader_comment=gr.grader_comment))

    return GradeResponse(results=resp_items)

@router.post("/batch", response_model=BatchGradeUngradedResponse, summary="批量处理未评分数据")
async def batch_grade_ungraded(req: BatchGradeUngradedRequest):
    """
    批量处理指定考试的所有未评分数据。
    优化：将所有未评分作答按20个为一批送入评分，评分后立即保存到数据库，避免内存积压。
    这是专门为大规模阅卷场景设计的接口：
    1. 自动获取所有未评分的数据
    2. 按20个为一批评分并保存，保证即阅卷即保存
    3. 保留异常处理和统计逻辑
    Args:
        req: 包含考试ID、评分模式和用户ID的请求
    Returns:
        批量处理结果，包含成功/失败统计和详细结果
    """
    # 1. 获取试卷信息
    paper = get_exam_paper(req.exam_id)
    if not paper:
        raise HTTPException(status_code=404, detail=f"试卷 {req.exam_id} 不存在")
    
    # 2. 获取未评分数据
    ungraded_data = get_ungraded_results(req.exam_id)
    if not ungraded_data:
        return BatchGradeUngradedResponse(
            total_processed=0,
            success_count=0,
            failed_count=0,
            results=[],
            errors=["没有找到未评分的数据"]
        )
    
    # 3. 构建 question_id 到 question 对象的映射
    question_map = {q.id: q for q in paper.questions}
    
    # 4. 将所有未评分作答打平成大列表，按20个为一批处理
    all_results = []
    all_errors = []
    success_count = 0
    failed_count = 0
    batch = []
    for item in ungraded_data:
        batch.append(item)
        if len(batch) == 20:
            try:
                # 组装本批次的题目对象和答案
                questions = []
                answers = []
                valid_indices = []
                for idx, b in enumerate(batch):
                    qobj = question_map.get(b["question_id"])
                    if qobj:
                        questions.append(qobj)
                        answers.append(b["recognized_text"])
                        valid_indices.append(idx)
                    else:
                        all_errors.append(f"题目 {b['question_id']} 不在试卷中")
                        failed_count += 1
                if questions:
                    grade_results = perform_grade(questions, answers, req.mode, use_concurrent=True)
                    for i, gr in enumerate(grade_results):
                        bidx = valid_indices[i]
                        bitem = batch[bidx]
                        result = GradeResult(
                            exam_id=req.exam_id,
                            student_id=bitem["student_id"],
                            question_id=bitem["question_id"],
                            score=gr.score,
                            grader_comment=gr.grader_comment
                        )
                        upsert_grade_result(result, user_id=req.user_id)
                        all_results.append(GradeItem(
                            question_id=bitem["question_id"],
                            score=gr.score,
                            grader_comment=gr.grader_comment
                        ))
                        success_count += 1
                        logger.info(f"成功处理批次: {success_count} 条")

            except Exception as e:
                logger.error(f"处理批次时出错: {str(e)}")
                all_errors.append(f"处理批次时出错: {str(e)}")
                failed_count += len(batch)
            batch = []
    # 处理剩余不足20个的
    if batch:
        try:
            questions = []
            answers = []
            valid_indices = []
            for idx, b in enumerate(batch):
                qobj = question_map.get(b["question_id"])
                if qobj:
                    questions.append(qobj)
                    answers.append(b["recognized_text"])
                    valid_indices.append(idx)
                else:
                    all_errors.append(f"题目 {b['question_id']} 不在试卷中")
                    failed_count += 1
            if questions:
                grade_results = perform_grade(questions, answers, req.mode, use_concurrent=True)
                for i, gr in enumerate(grade_results):
                    bidx = valid_indices[i]
                    bitem = batch[bidx]
                    result = GradeResult(
                        exam_id=req.exam_id,
                        student_id=bitem["student_id"],
                        question_id=bitem["question_id"],
                        score=gr.score,
                        grader_comment=gr.grader_comment
                    )
                    upsert_grade_result(result, user_id=req.user_id)
                    all_results.append(GradeItem(
                        question_id=bitem["question_id"],
                        score=gr.score,
                        grader_comment=gr.grader_comment
                    ))
                    success_count += 1
        except Exception as e:
            logger.error(f"处理批次时出错: {str(e)}")
            all_errors.append(f"处理批次时出错: {str(e)}")
            failed_count += len(batch)

    logger.info(f"处理批次完成: 成功 {success_count} 条, 失败 {failed_count} 条")
    # 5. 更新学生总分
    batch_update_students_total_score(req.exam_id)
    return BatchGradeUngradedResponse(
        total_processed=len(ungraded_data),
        success_count=success_count,
        failed_count=failed_count,
        results=all_results,
        errors=all_errors
    )

@router.put("/", response_model=GradeResponse, summary="保存评分结果")
async def upsert_grade_result_endpoint(req: UpsertGradeRequest):
    """
    接收评分结果并批量写入数据库。
    这个接口专门用于初始评分后的数据持久化。
    """
    resp_items: List[GradeItem] = []
    for answer in req.answers:
        grade_result = GradeResult(
            exam_id=req.exam_id,
            student_id=req.student_id,
            question_id=answer.question_id,
            score=answer.score,
            grader_comment=answer.grader_comment
        )
        try:
            upsert_grade_result(grade_result, user_id=req.user_id)
            resp_items.append(answer)
        except Exception as exc:
            # 在循环中，如果一个失败了，最好能记录日志并继续
            # 但为了保持与旧逻辑一致，我们暂时直接抛出异常
            raise HTTPException(status_code=500, detail=f"写入阅卷结果失败: {exc}")
            
    return GradeResponse(results=resp_items)
