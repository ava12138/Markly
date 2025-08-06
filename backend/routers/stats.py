from __future__ import annotations

import logging
from fastapi import APIRouter, HTTPException, Depends
from utils.text_utils import calculate_dynamic_thresholds
from typing import Optional

from db import (
    get_system_overview_stats,
    get_exam_detailed_stats,
    get_grading_status_stats,
    get_total_score_pairs,
    get_item_score_pairs,
    list_questions_by_exam,
)
from backend.deps import require_authenticated_user
from backend.schemas import (
    ExamStatsInfo, 
    SystemOverviewResponse,
    GradingStatusResponse,
    QualityComparisonResponse,
    ClearMismatchedResponse,
    StudentsByScoreRangeResponse
)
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


@router.get("/grading-status/{exam_id}", response_model=GradingStatusResponse, summary="获取试卷阅卷情况统计")
async def get_grading_status(
    exam_id: str,
    current_user: User = Depends(require_authenticated_user)
):
    """
    获取指定试卷的阅卷情况统计信息
    
    Args:
        exam_id: 试卷ID
        
    Returns:
        包含分数分布、平均分、及格率等统计信息的标准化响应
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
        # 分数分布统计（0分单独一个区间，其他分数按区间划分）
        import math
        max_bins = 6
        # 统计0分学生数
        zero_score_count = sum(1 for s in total_scores if s == 0)
        # 非0分学生
        non_zero_scores = [s for s in total_scores if s > 0]
        
        score_distribution = []
        
        # 添加0分区间
        if zero_score_count > 0:
            score_distribution.append({
                "range": "0",
                "count": zero_score_count,
                "percentage": round(zero_score_count / student_count * 100, 1) if student_count > 0 else 0
            })
        
        # 处理非0分区间
        if non_zero_scores:
            # 使用试卷总分来划分区间，而不是学生实际最高分
            interval_count = min(max_bins - 1, total_score)  # 减去0分区间，最多5个有分区间
            if interval_count > 0:
                interval_size = math.ceil(total_score / interval_count)
                
                for i in range(interval_count):
                    start_score = i * interval_size + 1  # 从1开始
                    # 最后一个区间到试卷总分
                    end_score = total_score if i == interval_count - 1 else (i + 1) * interval_size
                    count = sum(1 for s in non_zero_scores if start_score <= s <= end_score)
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
        
        return GradingStatusResponse(
            exam_id=exam_id,
            exam_name=raw.get("exam_name", ""),
            total_score=total_score,
            student_count=student_count,
            graded_student_count=graded_student_count,
            grading_completion_rate=round(graded_student_count / student_count * 100, 1) if student_count > 0 else 0,
            avg_score=round(avg_score, 2),
            max_score=round(max_score, 2),
            min_score=round(min_score, 2),
            graded_count=len(total_scores),
            pass_threshold=pass_threshold,
            pass_count=pass_count,
            pass_rate=round(pass_count / student_count * 100, 1) if student_count > 0 else 0,
            score_distribution=score_distribution,
            top_students=top_students,
            question_difficulty=question_difficulty
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取试卷 {exam_id} 阅卷情况统计失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取阅卷情况统计失败: {str(e)}")


@router.get("/students-by-score-range/{exam_id}", response_model=StudentsByScoreRangeResponse, summary="获取分数区间学生明细")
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
        return StudentsByScoreRangeResponse(**result)
    except Exception as e:
        logger.error(f"获取分数区间学生明细失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取分数区间学生明细失败: {str(e)}") 

@router.get("/quality-comparison/{exam_id}", response_model=QualityComparisonResponse, summary="获取质量对比数据")
async def get_quality_comparison(
    exam_id: str,
    current_user: User = Depends(require_authenticated_user)
):
    """
    获取指定试卷的质量对比数据

    Args:
        exam_id: 试卷ID
        current_user: 当前登录用户

    Returns:
        标准化的质量对比数据响应
    """
    logger.info(f"用户 {current_user.username} 请求试卷 {exam_id} 的质量对比数据")
    try:
        questions = list_questions_by_exam(exam_id)
        
        #   动态计算阈值
        total_threshold, item_thresholds = calculate_dynamic_thresholds(questions)
        
        #   获取原始数据
        total_score_pairs = get_total_score_pairs(exam_id)
        item_score_pairs = get_item_score_pairs(exam_id)

        #   总分对比
        total_comparison = []
        anomaly_count_total = 0
        for row in total_score_pairs:
            manual = row.get("manual_score") or 0
            ai = row.get("ai_score") or 0
            diff = abs(manual - ai)
            
            # 判断异常情况：人工0分但AI有分
            if manual == 0 and ai > 0:
                flag = 3  # 异常
                anomaly_count_total += 1
            elif diff == 0:
                flag = 1  # 一致
            elif diff <= total_threshold:
                flag = 2  # 阈值内
            else:
                flag = 0  # 不一致
            total_comparison.append({
                **row,
                "compare_flag": flag
            })

        #   逐题对比
        item_comparison = []
        anomaly_count_item = 0
        for row in item_score_pairs:
            manual = row.get("manual_score") or 0
            ai = row.get("ai_score") or 0
            diff = abs(manual - ai)
            
            # 获取该题的阈值
            question_id = int(row.get("question_id", 0))
            item_threshold = item_thresholds.get(question_id, 1.0)  # 默认阈值
            
            # 判断异常情况：人工0分但AI有分
            if manual == 0 and ai > 0:
                flag = 3  # 异常
                anomaly_count_item += 1
            elif diff == 0:
                flag = 1  # 一致
            elif diff <= item_threshold:
                flag = 2  # 阈值内
            else:
                flag = 0  # 不一致
            item_comparison.append({
                **row,
                "compare_flag": flag
            })

        logger.info(f"质检对比统计: 总分异常={anomaly_count_total}, 逐题异常={anomaly_count_item}")

        #   统计
        all_flags = [r["compare_flag"] for r in total_comparison] + [r["compare_flag"] for r in item_comparison]
        total_count = len(all_flags)
        match_count = all_flags.count(1)
        threshold_count = all_flags.count(2)
        mismatch_count = all_flags.count(0)
        anomaly_count = all_flags.count(3)
        match_rate = match_count / total_count if total_count else 0.0
        threshold_rate = threshold_count / total_count if total_count else 0.0
        mismatch_rate = mismatch_count / total_count if total_count else 0.0
        anomaly_rate = anomaly_count / total_count if total_count else 0.0
        stats = {
            "total_count": total_count,
            "match_count": match_count,
            "threshold_count": threshold_count,
            "mismatch_count": mismatch_count,
            "anomaly_count": anomaly_count,
            "match_rate": match_rate,
            "threshold_rate": threshold_rate,
            "mismatch_rate": mismatch_rate,
            "anomaly_rate": anomaly_rate,
        }

        return QualityComparisonResponse(
            total_comparison=total_comparison,
            item_comparison=item_comparison,
            stats=stats
        )
    except Exception as e:
        logger.error(f"获取试卷 {exam_id} 质量对比数据失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取质量对比数据失败: {str(e)}")


@router.post("/quality-comparison/{exam_id}/clear-mismatched", response_model=ClearMismatchedResponse, summary="清空不一致数据")
async def clear_mismatched_data(
    exam_id: str,
    question_id: Optional[int] = None,
    compare_flag: Optional[int] = None,
    clear_recognition: bool = False,
    current_user: User = Depends(require_authenticated_user)
):
    """
    清空质量对比中不一致的数据，以便重新识别和阅卷
    
    Args:
        exam_id: 试卷ID
        question_id: 题号筛选（可选）
        compare_flag: 比对结果筛选（可选，0=不一致，1=一致，2=阈值内）
        clear_recognition: 是否同时清除识别内容（可选，默认False）
        current_user: 当前登录用户
    
    Returns:
        标准化的清空结果响应
    """
    logger.info(f"用户 {current_user.username} 请求清空试卷 {exam_id} 的不一致数据，筛选条件: question_id={question_id}, compare_flag={compare_flag}, clear_recognition={clear_recognition}")
    
    try:
        # 如果有筛选条件，使用新的带筛选条件的清理函数
        if question_id is not None or compare_flag is not None or clear_recognition:
            from db.misc_repo import clear_mismatched_results_with_filters
            affected_count = clear_mismatched_results_with_filters(
                exam_id, question_id, compare_flag, clear_recognition
            )
        else:
            # 保持原有行为，清理所有不一致数据
            from db.misc_repo import clear_mismatched_results_for_quality_comparison
            affected_count = clear_mismatched_results_for_quality_comparison(exam_id, clear_recognition)
        
        return ClearMismatchedResponse(
            exam_id=exam_id,
            affected_count=affected_count,
            message=f"成功清空 {affected_count} 条不一致的记录",
            filters={
                "question_id": question_id,
                "compare_flag": compare_flag,
                "clear_recognition": clear_recognition
            }
        )
        
    except Exception as e:
        logger.error(f"清空试卷 {exam_id} 不一致数据失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"清空不一致数据失败: {str(e)}")