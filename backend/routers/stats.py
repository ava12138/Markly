from __future__ import annotations

import logging
from fastapi import APIRouter, HTTPException, Depends, Query
from fastapi.responses import StreamingResponse, Response
from typing import Optional, Dict, Any

from db import (
    get_system_overview_stats,
    get_exam_detailed_stats,
    get_grading_status_stats,
)
from backend.deps import require_authenticated_user
from backend.schemas import (
    ExamStatsInfo, 
    SystemOverviewResponse,
    GradingStatusResponse,
    QualityComparisonResponse,
    QualityComparisonQuery,
    QualityComparisonItem,
    QualityComparisonStats,
    QualityComparisonPagination,
    ClearMismatchedResponse,
    StudentsByScoreRangeResponse,
    BaseResponse,
    ErrorResponse,
    create_data_response,
    create_error_response_pydantic
)
from backend.error_codes import ErrorCodes, ErrorMessages
from schemas import User

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/stats",
    tags=["统计与报表"],
)

# ===== API 端点 =====

@router.get("/overview", response_model=BaseResponse, summary="获取系统概览统计")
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
        
        overview_response = SystemOverviewResponse(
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
        return create_data_response(overview_response)
        
    except Exception as e:
        logger.error(f"获取系统概览统计失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取系统统计信息失败: {str(e)}")


@router.get("/exam/{exam_id}", response_model=BaseResponse, summary="获取单个试卷统计")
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
            logger.error(f"试卷 {exam_id} 不存在或无统计数据")
            return create_error_response_pydantic(ErrorCodes.EXAM_NOT_FOUND)
        
        exam_stats = ExamStatsInfo(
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
        return create_data_response(exam_stats)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取试卷 {exam_id} 统计信息失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取试卷统计信息失败: {str(e)}")


@router.get("/grading-status/{exam_id}", response_model=BaseResponse, summary="获取试卷阅卷情况统计")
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
        
        grading_status = GradingStatusResponse(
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
        return create_data_response(grading_status)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取试卷 {exam_id} 阅卷情况统计失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取阅卷情况统计失败: {str(e)}")


@router.get("/students-by-score-range/{exam_id}", response_model=BaseResponse, summary="获取分数区间学生明细")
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
        score_range_response = StudentsByScoreRangeResponse(**result)
        return create_data_response(score_range_response)
    except Exception as e:
        logger.error(f"获取分数区间学生明细失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取分数区间学生明细失败: {str(e)}") 

@router.post("/quality-comparison/{exam_id}", response_model=BaseResponse, summary="获取质量对比数据")
async def get_quality_comparison(
    exam_id: str,
    query: Optional[QualityComparisonQuery] = None,
    page: Optional[int] = Query(None, ge=1),
    page_size: Optional[int] = Query(None, ge=1, le=100),
    order_by: Optional[str] = Query(None),
    order_desc: Optional[bool] = Query(None),
    current_user: User = Depends(require_authenticated_user)
):
    """
    获取指定试卷的质量对比数据（支持筛选和分页）

    Args:
        exam_id: 试卷ID
        query: 查询参数（筛选条件、分页等）
        current_user: 当前登录用户

    Returns:
        标准化的质量对比数据响应
    """
    logger.info(f"用户 {current_user.username} 请求试卷 {exam_id} 的质量对比数据")
    
    # 使用默认查询参数
    if query is None:
        query = QualityComparisonQuery()
    
    try:
        # URL 查询串覆盖 body 中的分页与排序参数（若提供）
        effective_page = page if page is not None else query.page
        effective_page_size = page_size if page_size is not None else query.page_size
        effective_order_by = order_by if order_by is not None else query.order_by
        effective_order_desc = order_desc if order_desc is not None else query.order_desc

        # 构建筛选参数
        filters = query.filters
        comparison_type = filters.comparison_type if filters else None
        compare_flags = filters.compare_flags if filters else None
        question_ids = filters.question_ids if filters else None
        secret_codes = filters.secret_codes if filters else None
        custom_threshold = filters.custom_threshold if filters else None
        
        # 分页查询路由专注于分页数据，不再处理全局统计
        # 全局统计请使用专门的 /quality-comparison-global-stats/{exam_id} API
        filtered_global_stats = {
            "total_records": 0,  # 将由分页查询结果填充
            "comparison_type_stats": {"total": {}, "item": {}},
            "flag_stats": {},
            "flag_rates": {}
        }
        
        # 统一使用快速分页查询
        from db import get_quality_comparison_data_fast
        paged_data = get_quality_comparison_data_fast(
            exam_id=exam_id,
            comparison_type=comparison_type,
            compare_flags=compare_flags,
            question_ids=question_ids,
            secret_codes=secret_codes,
            page=effective_page,
            page_size=effective_page_size,
            order_by=effective_order_by,
            order_desc=effective_order_desc,
            custom_threshold=custom_threshold
        )
        
        # 转换为响应格式
        items = []
        for item_data in paged_data["items"]:
            items.append(QualityComparisonItem(
                exam_id=item_data["exam_id"],
                secret_code=item_data["secret_code"],
                question_id=item_data["question_id"],
                manual_score=item_data["manual_score"],
                ai_score=item_data["ai_score"],
                score_diff=item_data["score_diff"],
                compare_flag=item_data["compare_flag"],
                threshold=item_data["threshold"],
                absent=item_data["absent"]
            ))
        
        pagination = QualityComparisonPagination(**paged_data["pagination"])
        global_stats = QualityComparisonStats(**filtered_global_stats)
        
        quality_comparison = QualityComparisonResponse(
            items=items,
            pagination=pagination,
            global_stats=global_stats,
            filters_applied=filters
        )
        
        logger.info(f"成功获取试卷 {exam_id} 质量对比数据，页码={effective_page}, 总记录数={pagination.total_records}")
        return create_data_response(quality_comparison)
        
    except Exception as e:
        logger.error(f"获取试卷 {exam_id} 质量对比数据失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取质量对比数据失败: {str(e)}")

@router.get("/quality-comparison-global-stats/{exam_id}")
async def get_quality_comparison_global_stats(
    exam_id: str,
    compare_flag: Optional[int] = Query(None, description="筛选对比标志: 0=不一致, 1=完全一致, 2=阈值内, 3=异常, 4=高质量, 5=奖励分"),
    question_id: Optional[int] = Query(None, description="筛选题目ID"),
    custom_threshold: Optional[float] = Query(None, description="自定义对比阈值"),
    current_user: User = Depends(require_authenticated_user)
) -> BaseResponse:
    """
    获取质量对比全局统计信息
    专门用于获取全局统计，不包含分页数据，提高前端性能
    """
    try:
        logger.info(f"获取试卷 {exam_id} 的质量对比全局统计，筛选条件:   compare_flag={compare_flag}, question_id={question_id}, custom_threshold={custom_threshold}")
        
        # 调用数据库层的全局统计函数（避免命名冲突）
        from db import get_quality_comparison_global_stats as get_global_stats_db
        global_stats_data = get_global_stats_db(
            exam_id, 
            compare_flag=compare_flag, 
            question_id=question_id,
            custom_threshold=custom_threshold
        )
        
        # 直接返回全局统计数据
        response_data = {
            "exam_id": exam_id,
            "global_stats": global_stats_data,
            "message": "全局统计获取成功"
        }
        
        logger.info(f"成功获取试卷 {exam_id} 全局统计，总记录数={global_stats_data.get('total_records', 0)}")
        return create_data_response(response_data)
        
    except Exception as e:
        logger.error(f"获取质量对比全局统计失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取全局统计失败: {str(e)}")

@router.post("/quality-comparison/{exam_id}/clear-mismatched", response_model=BaseResponse, summary="清空不一致数据")
async def clear_mismatched_data(
    exam_id: str,
    question_id: Optional[int] = None,
    compare_flag: Optional[int] = None,
    clear_recognition: bool = False,
    custom_threshold: Optional[float] = Query(None, description="自定义对比阈值"),
    current_user: User = Depends(require_authenticated_user)
):
    """
    清空质量对比中不一致的数据，以便重新识别和阅卷
    
    Args:
        exam_id: 试卷ID
        question_id: 题号筛选（可选）
        compare_flag: 比对结果筛选（可选，0=不一致，1=一致，2=阈值内，3=异常，4=高质量，5=奖励分）
        clear_recognition: 是否同时清除识别内容（可选，默认False）
        custom_threshold: 自定义阈值（可选）
        current_user: 当前登录用户
    
    Returns:
        标准化的清空结果响应
    """
    logger.info(f"用户 {current_user.username} 请求清空试卷 {exam_id} 的不一致数据，筛选条件: question_id={question_id}, compare_flag={compare_flag}, clear_recognition={clear_recognition}, custom_threshold={custom_threshold}")
    
    try:
        # 如果有筛选条件，使用新的带筛选条件的清理函数
        if question_id is not None or compare_flag is not None or clear_recognition or custom_threshold is not None:
            from db import clear_mismatched_results_with_filters
            affected_count = clear_mismatched_results_with_filters(
                exam_id, question_id, compare_flag, clear_recognition, custom_threshold=custom_threshold
            )
        
        # 根据 compare_flag 动态生成更准确的提示文案
        label_map = {0: "不一致", 1: "一致", 2: "阈值内", 3: "异常", 4: "高质量", 5: "奖励分"}
        if compare_flag is not None:
            label = label_map.get(compare_flag, "符合筛选条件")
            message_text = f"成功清空 {affected_count} 条{label}记录"
        else:
            message_text = f"成功清空 {affected_count} 条不一致的记录"

        clear_mismatched = ClearMismatchedResponse(
            exam_id=exam_id,
            affected_count=affected_count,
            message=message_text,
            filters={
                "question_id": question_id,
                "compare_flag": compare_flag,
                "clear_recognition": clear_recognition
            }
        )
        return create_data_response(clear_mismatched)
        
    except Exception as e:
        logger.error(f"清空试卷 {exam_id} 不一致数据失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"清空不一致数据失败: {str(e)}")

# ===== 按题号+分数清理结果 =====
@router.post("/clear-by-question-score/{exam_id}", response_model=BaseResponse, summary="按题号+分数清理结果")
async def clear_by_question_and_score(
    exam_id: str,
    question_id: int = Query(..., description="题号"),
    score: float = Query(..., description="分数"),
    clear_recognition: bool = False,
    current_user: User = Depends(require_authenticated_user)
):
    """
    清理指定试卷下，特定题号且分数等于指定值的结果。
    可选同时清空识别文本。
    """
    logger.info(
        f"用户 {current_user.username} 请求按题号+分数清理结果: exam_id={exam_id}, question_id={question_id}, score={score}, clear_recognition={clear_recognition}"
    )
    try:
        from db import clear_results_by_question_and_score
        affected_count = clear_results_by_question_and_score(
            exam_id, question_id, score, clear_recognition
        )
        resp = ClearMismatchedResponse(
            exam_id=exam_id,
            affected_count=affected_count,
            message=f"成功清空 {affected_count} 条记录（题号{question_id}, 分数{score}）",
            filters={
                "question_id": question_id,
                "score": score,
                "clear_recognition": clear_recognition,
            },
        )
        return create_data_response(resp)
    except Exception as e:
        logger.error(
            f"按题号+分数清理结果失败: exam_id={exam_id}, question_id={question_id}, score={score}, clear_recognition={clear_recognition}, error={e}",
            exc_info=True,
        )
        raise HTTPException(status_code=500, detail=f"按题号+分数清理结果失败: {str(e)}")

# ===== 导出质量对比数据（CSV/XLSX） =====
@router.post("/quality-comparison/{exam_id}/export", summary="导出质量对比数据（CSV/XLSX）")
async def export_quality_comparison(
    exam_id: str,
    query: Optional[QualityComparisonQuery] = None,
    export_format: str = Query("xlsx", description="导出格式: csv | xlsx"),
    export_scope: str = Query("anomaly", description="导出范围: anomaly(默认，仅异常=3) | all | high_quality(高质量=4) | reward(奖励分=5)"),
    include_comment: bool = Query(False, description="CSV是否包含评分理由（逐题导出，来自results.grader_comment）"),
    current_user: User = Depends(require_authenticated_user)
):
    """
    导出指定试卷的质量对比数据。

    - 参数结构与分页查询保持一致，使用 `QualityComparisonQuery` 中的 `filters` 字段传入筛选条件。
    - 通过 `export_scope` 和/或 `filters.compare_flags` 控制导出范围；若未提供 compare_flags，且 export_scope=anomaly，则默认 compare_flags=[3]（异常）。
    - 导出格式支持 DBF（必须）和 CSV（可选）。
    - 返回为文件下载流（StreamingResponse），不使用 create_data_response 包装。
    """
    try:
        # 构建有效参数，与分页端点保持一致
        if query is None:
            query = QualityComparisonQuery()

        filters = query.filters
        comparison_type = filters.comparison_type if filters else None
        compare_flags = filters.compare_flags if filters else None
        question_ids = filters.question_ids if filters else None
        secret_codes = filters.secret_codes if filters else None

        # 默认 comparison_type 为 total，保持与UI一致的可用性
        if not comparison_type:
            comparison_type = "total"

        # 如未指定 compare_flags，根据 export_scope 设置默认值
        if not compare_flags:
            if export_scope == "anomaly":
                compare_flags = [3]
            elif export_scope == "high_quality":
                compare_flags = [4]
            elif export_scope == "reward":
                compare_flags = [5]

        # 查询全量导出数据（不分页）
        from db.stats_repo import get_quality_comparison_export_rows
        rows = get_quality_comparison_export_rows(
            exam_id=exam_id,
            comparison_type=comparison_type,
            compare_flags=compare_flags,
            question_ids=question_ids,
            secret_codes=secret_codes,
        )

        # 根据 comparison_type 和导出格式决定列与映射
        if export_format.lower() == "csv":
            if comparison_type == "total":
                header_csv = ["ksh", "mh", "ai分数", "人工分数", "分差"]
            else:
                header_csv = ["ksh", "mh", "题号", "ai分数", "人工分数", "分差"]
                if include_comment:
                    header_csv.append("评分理由")

            def map_row_csv(row: Dict[str, Any]) -> Dict[str, Any]:
                if comparison_type == "total":
                    return {
                        "ksh": row.get("ksh"),
                        "mh": row.get("mh"),
                        "ai分数": row.get("ai分数"),
                        "人工分数": row.get("人工分数"),
                        "分差": row.get("分差"),
                    }
                else:
                    mapped = {
                        "ksh": row.get("ksh"),
                        "mh": row.get("mh"),
                        "题号": row.get("题号"),
                        "ai分数": row.get("ai分数"),
                        "人工分数": row.get("人工分数"),
                        "分差": row.get("分差"),
                    }
                    if include_comment:
                        mapped["评分理由"] = row.get("评分理由", row.get("grader_comment", ""))
                    return mapped
            mapped_rows = [map_row_csv(r) for r in rows]
        else:
            if comparison_type == "total":
                header_xlsx = ["ksh", "mh", "ai分数", "人工分数", "分差"]
            else:
                header_xlsx = ["ksh", "mh", "题号", "ai分数", "人工分数", "分差"]
                if include_comment:
                    header_xlsx.append("评分理由")

            def map_row_xlsx(row: Dict[str, Any]) -> Dict[str, Any]:
                if comparison_type == "total":
                    return {
                        "ksh": row.get("ksh"),
                        "mh": row.get("mh"),
                        "ai分数": row.get("ai分数"),
                        "人工分数": row.get("人工分数"),
                        "分差": row.get("分差"),
                    }
                else:
                    mapped = {
                        "ksh": row.get("ksh"),
                        "mh": row.get("mh"),
                        "题号": row.get("题号"),
                        "ai分数": row.get("ai分数"),
                        "人工分数": row.get("人工分数"),
                        "分差": row.get("分差"),
                    }
                    if include_comment:
                        mapped["评分理由"] = row.get("评分理由", row.get("grader_comment", ""))
                    return mapped
            mapped_rows = [map_row_xlsx(r) for r in rows]

        # 生成文件名
        scope_tag = (
            "anomaly" if (compare_flags == [3] or export_scope == "anomaly")
            else ("high_quality" if (compare_flags == [4] or export_scope == "high_quality")
                  else ("reward" if (compare_flags == [5] or export_scope == "reward") else "all"))
        )
        filename_base = f"quality_comparison_{exam_id}_{comparison_type}_{scope_tag}"

        if export_format.lower() == "csv":
            import io
            import csv
            buf = io.StringIO()
            writer = csv.writer(buf)
            header = header_csv
            writer.writerow(header)
            for r in mapped_rows:
                writer.writerow([r.get(col, "") for col in header])
            buf.seek(0)
            content = buf.read().encode("utf-8-sig")
            headers = {
                "Content-Disposition": f"attachment; filename={filename_base}.csv"
            }
            return Response(content=content, media_type="text/csv; charset=utf-8", headers=headers)
        else:
            # XLSX 导出
            import io
            try:
                from openpyxl import Workbook
            except ImportError as ie:
                logger.error(f"openpyxl 未安装，无法导出XLSX: {ie}")
                raise HTTPException(status_code=500, detail="服务器缺少openpyxl库，无法导出XLSX")

            wb = Workbook(write_only=True)
            ws = wb.create_sheet()
            ws.append(header_xlsx)

            def _sanitize_cell(v: Any):
                import re
                if v is None:
                    return ""
                if isinstance(v, (int, float, bool)):
                    return v
                s = str(v)
                # 移除 openpyxl 不允许的控制字符
                s = re.sub(r"[\x00-\x08\x0B-\x0C\x0E-\x1F]", "", s)
                return s

            for r in mapped_rows:
                row_values = [_sanitize_cell(r.get(col, "")) for col in header_xlsx]
                ws.append(row_values)
            buf = io.BytesIO()
            wb.save(buf)
            content = buf.getvalue()
            headers = {
                "Content-Disposition": f"attachment; filename={filename_base}.xlsx"
            }
            return Response(content=content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=headers)

    except Exception as e:
        logger.error(f"导出质量对比数据失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"导出失败: {str(e)}")


def _build_dbf_bytes(columns: list, rows: list, encoding: str = "gbk") -> bytes:
    """
    生成一个简单的 dBase III (DBF) 文件字节。

    Args:
        columns: 列定义列表 [(name, type, size, decimal)]
        rows: 行数据列表 [dict]
        encoding: 字符串字段编码（默认 gbk）

    Returns:
        bytes: DBF 文件内容
    """
    import io
    import struct
    from datetime import datetime

    # 计算头与记录长度
    # dBase III 头部：32字节文件头 + 每列32字节字段描述 + 终止0x0D
    field_desc_len = 32
    header_len = 32 + field_desc_len * len(columns) + 1
    record_len = 1 + sum(col[2] for col in columns)  # 删除标记 + 字段长度

    buf = io.BytesIO()

    # 文件头
    version = 0x03  # dBASE III
    today = datetime.today()
    year = today.year - 1900
    header = struct.pack(
        "<BBBBIHH20x",
        version,
        year,
        today.month,
        today.day,
        len(rows),
        header_len,
        record_len,
    )
    buf.write(header)

    # 字段描述（每个字段描述固定32字节）
    for name, ftype, size, dec in columns:
        name_bytes = (name.upper()[:11]).encode("ascii", errors="ignore")
        name_padded = name_bytes + b"\x00" * (11 - len(name_bytes))
        # 结构: 11s(名称) + c(类型) + 4x(偏移占位) + B(长度) + B(小数) + 2x + B(work area) + 10x
        field = struct.pack(
            "<11sc4xBB2xB10x",
            name_padded,
            ftype.encode("ascii"),
            size,
            dec,
            0,
        )
        buf.write(field)

    # 头部结束标记
    buf.write(b"\r")

    def encode_field(value, ftype, size, dec):
        if ftype == "C":
            text = "" if value is None else str(value)
            raw = text.encode(encoding, errors="ignore")[:size]
            return raw.ljust(size, b" ")
        if ftype == "N":
            if value is None:
                s = "".rjust(size, " ")
            else:
                if dec and isinstance(value, (float, int)):
                    fmt = f"{{:>{size}.{dec}f}}"
                    s = fmt.format(float(value))
                else:
                    s = f"{value}".rjust(size, " ")
                if len(s) > size:
                    s = s[:size]
            return s.encode("ascii", errors="ignore")
        if ftype == "L":
            ch = b"?" if value is None else (b"T" if bool(value) else b"F")
            return ch
        # 兜底：用空格填充
        return b" " * size

    # 记录
    for r in rows:
        buf.write(b" ")  # 未删除标记
        for name, ftype, size, dec in columns:
            v = r.get(name)
            buf.write(encode_field(v, ftype, size, dec))

    # 文件结束标记
    buf.write(b"\x1A")
    return buf.getvalue()
