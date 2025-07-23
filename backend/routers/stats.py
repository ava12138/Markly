from __future__ import annotations

import logging
from fastapi import APIRouter, HTTPException, Depends

from db import (
    get_system_overview_stats,
    get_exam_detailed_stats,
    get_grading_status_stats,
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


@router.get("/grading-status/{exam_id}", summary="获取试卷阅卷情况统计")
async def get_grading_status(
    exam_id: str,
    current_user: User = Depends(require_authenticated_user)
):
    """
    获取指定试卷的阅卷情况统计信息
    
    Args:
        exam_id: 试卷ID
        
    Returns:
        包含分数分布、平均分、及格率等统计信息的字典
    """
    logger.info(f"用户 {current_user.username} 请求试卷 {exam_id} 的阅卷情况统计")
    try:
        # 调用repo层获取原始分数数据
        raw = get_grading_status_stats(exam_id)
        if not raw:
            raise HTTPException(status_code=404, detail=f"试卷 {exam_id} 不存在或无统计数据")
        # 业务层统计处理
        total_score = raw.get("total_score", 0)
        student_count = raw.get("student_count", 0)
        students = raw.get("students", [])
        questions = raw.get("questions", [])
        # 所有学生总分
        total_scores = [stu["total_score"] for stu in students]
        # 已评分学生数：只要有评分（哪怕为0分）都算已评分
        graded_student_count = sum(1 for stu in students if len(stu["scores"]) > 0)
        # 分数分布统计（最多6个区间，区间宽度自适应，最后一块右端为满分）
        import math
        max_bins = 6
        interval_count = min(max_bins, total_score if total_score > 0 else 1)
        interval_size = math.ceil(total_score / interval_count) if interval_count > 0 else 1
        score_distribution = []
        for i in range(interval_count):
            start_score = i * interval_size
            # 最后一块右端强制为满分
            end_score = total_score if i == interval_count - 1 else (i + 1) * interval_size - 1
            count = sum(1 for s in total_scores if start_score <= s <= end_score)
            if count > 0:
                score_distribution.append({
                    "range": f"{start_score}-{end_score}",
                    "count": count,
                    "percentage": round(count / student_count * 100, 1) if student_count > 0 else 0
                })
        # 平均分、最高分、最低分
        if total_scores:
            avg_score = sum(total_scores) / len(total_scores)
            max_score = max(total_scores)
            min_score = min(total_scores)
        else:
            avg_score = max_score = min_score = 0
        # 及格率统计（得分率>20%为及格）
        pass_threshold = total_score * 0.2 if total_score else 1
        pass_count = sum(1 for s in total_scores if s >= pass_threshold)
        # 学生分数排名（前20名）
        top_students = sorted(
            [
                {"secret_code": stu["secret_code"], "total_score": round(stu["total_score"], 2)}
                for stu in students
            ],
            key=lambda x: x["total_score"], reverse=True
        )[:20]
        # 题目难度分析（所有题目平均分，按题号升序）
        question_difficulty = []
        for q in questions:
            scores = q["scores"]
            if scores:
                avg_q = sum(scores) / len(scores)
                question_difficulty.append({
                    "question_id": q["question_id"],
                    "avg_score": round(avg_q, 2),
                    "graded_count": len(scores)
                })
        question_difficulty = sorted(question_difficulty, key=lambda x: x["question_id"])
        # 返回结构
        stats = {
            "exam_id": exam_id,
            "exam_name": raw.get("exam_name", ""),
            "total_score": total_score,
            "student_count": student_count,
            "graded_student_count": graded_student_count,
            "grading_completion_rate": round(graded_student_count / student_count * 100, 1) if student_count > 0 else 0,
            "avg_score": round(avg_score, 2),
            "max_score": round(max_score, 2),
            "min_score": round(min_score, 2),
            "graded_count": len(total_scores),
            "pass_threshold": pass_threshold,
            "pass_count": pass_count,
            "pass_rate": round(pass_count / student_count * 100, 1) if student_count > 0 else 0,
            "score_distribution": score_distribution,
            "top_students": top_students,
            "question_difficulty": question_difficulty
        }
        return stats
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取试卷 {exam_id} 阅卷情况统计失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取阅卷情况统计失败: {str(e)}")


@router.get("/students-by-score-range/{exam_id}", summary="获取分数区间学生明细")
async def get_students_by_score_range(
    exam_id: str,
    min_score: float,
    max_score: float,
    offset: int = 0,
    limit: int = 20,
    current_user: User = Depends(require_authenticated_user)
):
    """
    获取指定试卷、分数区间内的学生密号和总分，支持分页。
    """
    from db import get_students_by_score_range
    try:
        result = get_students_by_score_range(exam_id, min_score, max_score, offset, limit)
        return result
    except Exception as e:
        logger.error(f"获取分数区间学生明细失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取分数区间学生明细失败: {str(e)}") 