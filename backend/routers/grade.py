from __future__ import annotations

import os
import time
from fastapi import APIRouter, HTTPException, BackgroundTasks
from typing import List, Dict, Any

from db import upsert_grade_result, get_exam_paper, get_ungraded_results, batch_update_students_total_score
from backend.schemas import (
    GradeResponse, GradeItem, GradeRequest, UpsertGradeRequest,
    BatchGradeUngradedRequest, TaskStartResponse,
    BaseResponse, create_data_response, create_error_response_pydantic
)
from backend.error_codes import ErrorCodes
from core.graders import perform_grade
from core.task_manager import task_manager
from schemas import GradeResult
import logging

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/grade",
    tags=["智能评分"],
)

@router.post("/", response_model=BaseResponse, summary="单次阅卷")
async def grade_questions(req: GradeRequest):
    paper = get_exam_paper(req.exam_id)
    if not paper:
        logger.error(f"试卷 {req.exam_id} 不存在")
        return create_error_response_pydantic(ErrorCodes.EXAM_NOT_FOUND)

    qid_map = {q.id: q for q in paper.questions}
    questions, answers = [], []
    for item in req.answers:
        q = qid_map.get(item.question_id)
        if not q:
            return create_error_response_pydantic(ErrorCodes.GRADE_QUESTION_NOT_MATCH)
        questions.append(q)
        answers.append(item.answer_text)

    try:
        # 强制本地评分模式
        grade_results = perform_grade(questions, answers, "local")
    except Exception as exc:
        logger.error(f"评分失败: {exc}")
        return create_error_response_pydantic(
            ErrorCodes.GRADE_CALCULATE_FAILED,
            f"评分失败: {exc}"
        )

    resp_items: List[GradeItem] = []
    for gr in grade_results:
        resp_items.append(GradeItem(question_id=gr.question_id, score=gr.score, grader_comment=gr.grader_comment))

    return create_data_response({"results": [item.model_dump() for item in resp_items]})

@router.post("/batch", response_model=BaseResponse, summary="批量处理未评分数据")
async def batch_grade_ungraded(
    req: BatchGradeUngradedRequest,
    background_tasks: BackgroundTasks
):
    """
    异步批量处理指定考试的所有未评分数据。
    立即返回任务ID，实际处理在后台进行。
    Args:
        req: 包含考试ID、评分模式和用户ID的请求
        background_tasks: FastAPI后台任务管理器
    Returns:
        立即返回任务ID，实际处理在后台进行
    """
    logger.info(f"开始异步批量评分任务: 考试ID={req.exam_id}, 模式=local")
    
    # 1. 获取试卷信息
    paper = get_exam_paper(req.exam_id)
    if not paper:
        logger.error(f"试卷 {req.exam_id} 不存在")
        return create_error_response_pydantic(ErrorCodes.EXAM_NOT_FOUND)
    
    # 2. 获取未评分数据
    ungraded_data = get_ungraded_results(req.exam_id, req.question_id)
    if not ungraded_data:
        logger.error(f"没有找到未评分的数据")
        return create_data_response({
            "task_id": "",
            "status": "no_data",
            "message": "没有找到未评分的数据"
        })
    
    # 3. 创建任务 - 立即创建，不等待数据计算
    task_id = task_manager.create_task(
        task_type="grade_batch",
        total_items=len(ungraded_data),  # 直接设置正确的总数
        user_id=req.user_id,
        exam_id=req.exam_id,
        parameters={
            "mode": "local",
            "batch_size": int(os.getenv("GRADE_BATCH_SIZE", "20"))
        }
    )
    
    # 4. 启动后台任务
    background_tasks.add_task(
        _process_grade_batch_async,
        task_id=task_id,
        ungraded_data=ungraded_data,
        paper=paper,
        exam_id=req.exam_id,
        mode="local",
        user_id=req.user_id
    )
    
    # 5. 立即返回，不等待后台任务启动
    logger.info(f"异步批量评分任务已启动: task_id={task_id}")
    
    return create_data_response({
        "task_id": task_id,
        "status": "started",
        "message": "任务已启动，请通过task_id查询进度"
    })

@router.put("/", response_model=BaseResponse, summary="保存评分结果")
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
            logger.error(f"写入阅卷结果失败: {exc}")
            raise HTTPException(status_code=500, detail=f"写入阅卷结果失败: {exc}")
            
    return create_data_response({"results": [item.model_dump() for item in resp_items]})


@router.get("/progress/{task_id}", response_model=BaseResponse, summary="获取批量评分进度")
async def get_grade_progress(task_id: str):
    """获取批量评分处理的进度信息"""
    progress = task_manager.get_progress(task_id)
    if not progress:
        logger.error(f"未找到任务: {task_id}")
        return create_error_response_pydantic(ErrorCodes.TASK_NOT_FOUND)
    return create_data_response(progress)


async def _process_grade_batch_async(
    task_id: str,
    ungraded_data: List[Dict[str, Any]],
    paper,
    exam_id: str,
    mode: str,
    user_id: int
):
    """
    异步处理评分批量任务
    
    Args:
        task_id: 任务ID
        ungraded_data: 未评分数据列表
        paper: 试卷对象
        exam_id: 考试ID
        mode: 评分模式
        user_id: 用户ID
    """
    try:
        # 启动任务（总数已在创建时设置）
        task_manager.start_task(task_id)
        start_time = time.time()
        # 构建 question_id 到 question 对象的映射
        question_map = {q.id: q for q in paper.questions}
        
        # 配置参数
        BATCH_SIZE = int(os.getenv("GRADE_BATCH_SIZE", "20"))
        
        # 批量处理
        all_results = []
        all_errors = []
        success_count = 0
        failed_count = 0
        batch = []
        total_items = len(ungraded_data)  # 总任务数
        completed_items = 0  # 累计完成数
        
        for item in ungraded_data:
            
            batch.append(item)
            if len(batch) == BATCH_SIZE:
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
                        grade_results = perform_grade(questions, answers, mode, use_concurrent=True, task_id=task_id)
                        for i, gr in enumerate(grade_results):
                            bidx = valid_indices[i]
                            bitem = batch[bidx]
                            result = GradeResult(
                                exam_id=exam_id,
                                student_id=bitem["student_id"],
                                question_id=bitem["question_id"],
                                score=gr.score,
                                grader_comment=gr.grader_comment
                            )
                            upsert_grade_result(result, user_id=user_id)
                            all_results.append(GradeItem(
                                question_id=bitem["question_id"],
                                score=gr.score,
                                grader_comment=gr.grader_comment
                            ))
                            success_count += 1
                        
                        completed_items += len(batch)  # 更新累计完成数
                        logger.info(f"批次处理完成: 本批成功 {len(valid_indices)} 条, 失败 {len(batch) - len(valid_indices)} 条 | 累计完成 {completed_items}/{total_items} 条 (成功 {success_count} 条, 失败 {failed_count} 条)")
                    
                    # 更新进度
                    task_manager.update_progress(task_id, len(batch), success_count, failed_count)
                    
                except Exception as e:
                    logger.error(f"处理批次时出错: {str(e)}")
                    all_errors.append(f"处理批次时出错: {str(e)}")
                    failed_count += len(batch)
                    completed_items += len(batch)  # 更新累计完成数
                    task_manager.update_progress(task_id, len(batch), 0, len(batch))
                batch = []
        
        # 处理剩余不足BATCH_SIZE的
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
                    grade_results = perform_grade(questions, answers, mode, use_concurrent=True, task_id=task_id)
                    for i, gr in enumerate(grade_results):
                        bidx = valid_indices[i]
                        bitem = batch[bidx]
                        result = GradeResult(
                            exam_id=exam_id,
                            student_id=bitem["student_id"],
                            question_id=bitem["question_id"],
                            score=gr.score,
                            grader_comment=gr.grader_comment
                        )
                        upsert_grade_result(result, user_id=user_id)
                        all_results.append(GradeItem(
                            question_id=bitem["question_id"],
                            score=gr.score,
                            grader_comment=gr.grader_comment
                        ))
                        success_count += 1
                    
                    completed_items += len(batch)  # 更新累计完成数
                    logger.info(f"最后批次处理完成: 本批成功 {len(valid_indices)} 条, 失败 {len(batch) - len(valid_indices)} 条 | 累计完成 {completed_items}/{total_items} 条 (成功 {success_count} 条, 失败 {failed_count} 条)")
                    
                    # 更新进度
                    task_manager.update_progress(task_id, len(batch), success_count, failed_count)
                    
            except Exception as e:
                logger.error(f"处理最后批次时出错: {str(e)}")
                all_errors.append(f"处理最后批次时出错: {str(e)}")
                failed_count += len(batch)
                completed_items += len(batch)  # 更新累计完成数
                task_manager.update_progress(task_id, len(batch), 0, len(batch))

        finish_time = time.time()
        logger.info(f"异步批量评分完成: task_id={task_id}, 成功 {success_count} 条, 失败 {failed_count} 条, 耗时 {finish_time - start_time:.2f}秒")
        
        # 更新学生总分
        batch_update_students_total_score(exam_id)
        
    except Exception as e:
        error_msg = f"异步批量评分任务失败: {str(e)}"
        logger.error(error_msg)
        task_manager.mark_task_failed(task_id, error_msg)
