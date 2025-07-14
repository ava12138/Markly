from __future__ import annotations

import logging
from fastapi import APIRouter, HTTPException, Depends

from db import (
    get_system_overview_stats,
    get_exam_detailed_stats,
)
from backend.deps import require_authenticated_user
from backend.schemas import ExamStatsInfo, SystemOverviewResponse
from schemas import User

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/stats",
    tags=["统计与报表"],
)

# ===== API 端点 =====

@router.get("/overview", response_model=SystemOverviewResponse, summary="获取系统概览统计")
async def get_system_overview(
    current_user: User = Depends(require_authenticated_user)
):
    """
    获取系统概览统计信息，包括试卷、学生、任务进度等统计数据
    
    用于Dashboard界面显示系统整体状态
    """
    logger.info(f"用户 {current_user.username} 请求系统概览统计")
    
    try:
        # 调用repo层获取统计数据
        stats = get_system_overview_stats()
        
        # 计算进度百分比
        overall_ocr_progress = stats.get("ocr_completion_rate", 0) / 100
        overall_grading_progress = stats.get("grading_completion_rate", 0) / 100
        
        # 获取各试卷的详细统计信息
        from db import list_exam_papers
        exam_papers = list_exam_papers()
        exam_stats_list = []
        
        total_questions = 0
        total_ocr_tasks = 0
        total_grading_tasks = 0
        
        for exam_id, exam_paper in exam_papers.items():
            exam_stats = get_exam_detailed_stats(exam_id)
            if exam_stats:
                student_count = exam_stats.get("student_count", 0)
                question_count = exam_stats.get("question_count", 0)
                
                # 计算任务数：OCR任务数 = 学生数 × 题目数
                exam_ocr_tasks = student_count * question_count
                exam_grading_tasks = student_count * question_count
                
                total_questions += question_count
                total_ocr_tasks += exam_ocr_tasks
                total_grading_tasks += exam_grading_tasks
                
                exam_stats_list.append(ExamStatsInfo(
                    exam_id=exam_id,
                    exam_name=exam_stats.get("exam_name", "未知试卷"),
                    total_students=student_count,
                    total_questions=question_count,
                    ocr_progress=exam_stats.get("ocr_completion_rate", 0) / 100,
                    grading_progress=exam_stats.get("grading_completion_rate", 0) / 100,
                    avg_score=exam_stats.get("average_score", None),
                    max_score=None,
                    min_score=None
                ))
        
        return SystemOverviewResponse(
            total_exams=stats.get("total_exams", 0),
            total_students=stats.get("total_students", 0),
            total_questions=total_questions,
            total_ocr_tasks=total_ocr_tasks,
            completed_ocr_tasks=stats.get("ocr_completed", 0),
            total_grading_tasks=total_grading_tasks,
            completed_grading_tasks=stats.get("grading_completed", 0),
            overall_ocr_progress=overall_ocr_progress,
            overall_grading_progress=overall_grading_progress,
            recent_activity_count=stats.get("recent_activities", 0),
            exams=exam_stats_list
        )
        
    except Exception as e:
        logger.error(f"获取系统概览统计失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取系统统计信息失败: {str(e)}")


@router.get("/exam/{exam_id}", response_model=ExamStatsInfo, summary="获取单个试卷统计")
async def get_exam_stats(
    exam_id: str,
    current_user: User = Depends(require_authenticated_user)
):
    """
    获取指定试卷的详细统计信息
    
    Args:
        exam_id: 试卷ID
    """
    logger.info(f"用户 {current_user.username} 请求试卷 {exam_id} 的统计信息")
    
    try:
        # 调用repo层获取试卷详细统计
        stats = get_exam_detailed_stats(exam_id)
        
        if not stats:
            raise HTTPException(status_code=404, detail=f"试卷 {exam_id} 不存在或无统计数据")
        
        return ExamStatsInfo(
            exam_id=exam_id,
            exam_name=stats.get("exam_name", "未知试卷"),
            total_students=stats.get("student_count", 0),
            total_questions=stats.get("question_count", 0),
            ocr_progress=stats.get("ocr_completion_rate", 0) / 100,
            grading_progress=stats.get("grading_completion_rate", 0) / 100,
            avg_score=stats.get("average_score", None),
            max_score=None,  # 可以后续添加到stats_repo中
            min_score=None   # 可以后续添加到stats_repo中
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取试卷 {exam_id} 统计信息失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取试卷统计信息失败: {str(e)}") 