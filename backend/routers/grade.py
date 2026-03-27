from __future__ import annotations

import os
import time
from fastapi import APIRouter, HTTPException, BackgroundTasks
from typing import List, Dict, Any

from db import upsert_grade_result, get_exam_paper, get_ungraded_count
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
async def batch_grade_ungraded(req: BatchGradeUngradedRequest):
    """
    异步批量处理指定考试的所有未评分数据。
    立即返回任务ID，实际处理由Worker完成。

    流程：
    1. 创建任务（自动写入SQLite + Redis队列）
    2. 立即返回task_id

    Args:
        req: 包含考试ID、评分模式和用户ID的请求
    Returns:
        任务ID
    """
    logger.info(f"开始异步批量评分任务: 考试ID={req.exam_id}, 模式=local")

    # 1. 获取试卷信息
    paper = get_exam_paper(req.exam_id)
    if not paper:
        logger.error(f"试卷 {req.exam_id} 不存在")
        return create_error_response_pydantic(ErrorCodes.EXAM_NOT_FOUND)

    # 2. 统计未评分数据数量，不再读取全量数据
    # 这里我们只查询数量，实际的数据留给 Worker 去取
    ungraded_count = get_ungraded_count(req.exam_id, req.question_id)
    
    if ungraded_count == 0:
        logger.error(f"没有找到未评分的数据")
        return create_data_response({
            "task_id": "",
            "status": "no_data",
            "message": "没有找到未评分的数据"
        })

    # 3. 创建任务 - 自动写入SQLite + Redis队列
    # 注意：只存储元数据，不存储大量任务列表（由Worker从数据库查询）
    task_id = task_manager.create_task(
        task_type="grade_batch",
        total_items=ungraded_count,
        user_id=req.user_id,
        exam_id=req.exam_id,
        parameters={
            "mode": "local",
            "batch_size": int(os.getenv("GRADE_BATCH_SIZE", "20")),
            "question_id": req.question_id,
            "use_multi_agent": req.use_multi_agent,
        }
    )

    # 4. 立即返回，不等待Worker处理
    logger.info(f"异步批量评分任务已创建: task_id={task_id}, 等待Worker处理")

    return create_data_response({
        "task_id": task_id,
        "status": "queued",
        "message": "任务已入队，请通过task_id查询进度"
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
    DEPRECATED: 此函数已迁移到独立的Worker进程中，不再从Router调用。
    保留仅用于参考，实际批处理逻辑在 workers/grade_worker.py 中实现。
    """
    pass
