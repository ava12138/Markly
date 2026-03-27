"""stats_repo.py
Dashboard统计信息相关的数据访问操作。
"""
from __future__ import annotations
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta

from .manager import DatabaseManager
from . import DB_PATH

__all__ = [
    "get_system_overview_stats",
    "get_exam_detailed_stats",
    "get_grading_completion_stats",
    "get_ocr_completion_stats",
    "get_grading_status_stats",
    "get_students_by_score_range",
    "get_item_score_pairs",
    "get_quality_comparison_data_fast",
    "get_quality_comparison_global_stats",
    "get_quality_comparison_export_rows",
]

logger = logging.getLogger(__name__)


def get_system_overview_stats() -> Dict[str, Any]:
    """
    获取系统概览统计信息。
    
    Returns:
        包含试卷数量、学生总数、完成率等统计信息的字典
    """
    logger.debug("开始获取系统概览统计")
    
    db = _get_db()
    try:
        # 基础统计
        stats = {}
        
        # 试卷数量
        stats["total_exams"] = db.conn.execute("SELECT COUNT(*) FROM exams").fetchone()[0]
        
        # 学生总数（去重）
        stats["total_students"] = db.conn.execute(
            "SELECT COUNT(DISTINCT id) FROM students"
        ).fetchone()[0]
        
        # 图片总数
        stats["total_images"] = db.conn.execute("SELECT COUNT(*) FROM images").fetchone()[0]
        
        # OCR识别完成数
        stats["ocr_completed"] = db.conn.execute(
            "SELECT COUNT(*) FROM results WHERE recognized_text IS NOT NULL"
        ).fetchone()[0]
        
        # 评分完成数
        stats["grading_completed"] = db.conn.execute(
            "SELECT COUNT(*) FROM results WHERE score IS NOT NULL"
        ).fetchone()[0]
        
        # 计算完成率
        total_expected = db.conn.execute(
            "SELECT COUNT(*) FROM students s JOIN questions q ON s.exam_id = q.exam_id"
        ).fetchone()[0]
        
        stats["ocr_completion_rate"] = (stats["ocr_completed"] / total_expected * 100) if total_expected > 0 else 0
        stats["grading_completion_rate"] = (stats["grading_completed"] / total_expected * 100) if total_expected > 0 else 0
        
        # 最近7天活动数量
        seven_days_ago = (datetime.now() - timedelta(days=7)).isoformat()
        stats["recent_activities"] = db.conn.execute(
            "SELECT COUNT(*) FROM results WHERE updated_at >= ?",
            (seven_days_ago,)
        ).fetchone()[0]
        
        logger.info(f"成功获取系统概览统计: {stats}")
        return stats
        
    except Exception as e:
        logger.error(f"获取系统概览统计失败: {e}", exc_info=True)
        return {
            "total_exams": 0,
            "total_students": 0,
            "total_images": 0,
            "ocr_completed": 0,
            "grading_completed": 0,
            "ocr_completion_rate": 0,
            "grading_completion_rate": 0,
            "recent_activities": 0
        }
    finally:
        db.close()


def get_exam_detailed_stats(exam_id: str) -> Dict[str, Any]:
    """
    获取单个试卷的详细统计信息。
    
    Args:
        exam_id: 试卷ID
        
    Returns:
        试卷详细统计信息
    """
    logger.debug(f"开始获取试卷{exam_id}的详细统计")
    
    db = _get_db()
    try:
        # 基础信息
        exam_info = db.conn.execute(
            "SELECT name, description, total_score FROM exams WHERE exam_id = ?",
            (exam_id,)
        ).fetchone()
        
        if not exam_info:
            logger.warning(f"试卷{exam_id}不存在")
            return {}
        
        stats = {
            "exam_id": exam_id,
            "exam_name": exam_info[0],
            "description": exam_info[1],
            "total_score": exam_info[2]
        }
        
        # 学生数量
        stats["student_count"] = db.conn.execute(
            "SELECT COUNT(*) FROM students WHERE exam_id = ?",
            (exam_id,)
        ).fetchone()[0]
        
        # 题目数量
        stats["question_count"] = db.conn.execute(
            "SELECT COUNT(*) FROM questions WHERE exam_id = ?",
            (exam_id,)
        ).fetchone()[0]
        
        # 计算总任务数（应该等于学生数 × 题目数）
        total_tasks = stats["student_count"] * stats["question_count"]
        
        # OCR完成情况
        ocr_completed = db.conn.execute(
            "SELECT COUNT(*) FROM results WHERE exam_id = ? AND recognized_text IS NOT NULL",
            (exam_id,)
        ).fetchone()[0]
        
        stats["ocr_total"] = total_tasks
        stats["ocr_completed"] = ocr_completed
        stats["ocr_completion_rate"] = (ocr_completed / total_tasks * 100) if total_tasks > 0 else 0
        
        # 评分完成情况
        grade_completed = db.conn.execute(
            "SELECT COUNT(*) FROM results WHERE exam_id = ? AND score IS NOT NULL",
            (exam_id,)
        ).fetchone()[0]
        
        # 计算平均分
        avg_score = db.conn.execute(
            "SELECT AVG(score) FROM results WHERE exam_id = ? AND score IS NOT NULL",
            (exam_id,)
        ).fetchone()[0]
        
        stats["grading_total"] = total_tasks
        stats["grading_completed"] = grade_completed
        stats["grading_completion_rate"] = (grade_completed / total_tasks * 100) if total_tasks > 0 else 0
        stats["average_score"] = round(avg_score or 0, 2)
        
        logger.info(f"成功获取试卷{exam_id}详细统计")
        return stats
        
    except Exception as e:
        logger.error(f"获取试卷{exam_id}详细统计失败: {e}", exc_info=True)
        return {}
    finally:
        db.close()


def get_grading_completion_stats() -> List[Dict[str, Any]]:
    """
    获取各试卷的评分完成情况统计。
    
    Returns:
        各试卷评分完成情况列表
    """
    logger.debug("开始获取评分完成情况统计")
    
    db = _get_db()
    try:
        sql = """
        SELECT 
            e.exam_id,
            e.name as exam_name,
            COUNT(r.student_id) as total_tasks,
            COUNT(CASE WHEN r.score IS NOT NULL THEN 1 END) as completed_tasks,
            ROUND(
                COUNT(CASE WHEN r.score IS NOT NULL THEN 1 END) * 100.0 / COUNT(r.student_id), 
                2
            ) as completion_rate
        FROM exams e
        LEFT JOIN results r ON e.exam_id = r.exam_id
        GROUP BY e.exam_id, e.name
        ORDER BY completion_rate DESC
        """
        
        rows = db.conn.execute(sql).fetchall()
        
        stats = []
        for row in rows:
            stats.append({
                "exam_id": row[0],
                "exam_name": row[1],
                "total_tasks": row[2],
                "completed_tasks": row[3],
                "completion_rate": row[4] or 0
            })
        
        logger.debug(f"成功获取{len(stats)}个试卷的评分完成情况")
        return stats
        
    except Exception as e:
        logger.error(f"获取评分完成情况统计失败: {e}", exc_info=True)
        return []
    finally:
        db.close()


def get_ocr_completion_stats() -> List[Dict[str, Any]]:
    """
    获取各试卷的OCR识别完成情况统计。
    
    Returns:
        各试卷OCR完成情况列表
    """
    logger.debug("开始获取OCR完成情况统计")
    
    db = _get_db()
    try:
        sql = """
        SELECT 
            e.exam_id,
            e.name as exam_name,
            COUNT(r.student_id) as total_tasks,
            COUNT(CASE WHEN r.recognized_text IS NOT NULL THEN 1 END) as completed_tasks,
            ROUND(
                COUNT(CASE WHEN r.recognized_text IS NOT NULL THEN 1 END) * 100.0 / COUNT(r.student_id), 
                2
            ) as completion_rate
        FROM exams e
        LEFT JOIN results r ON e.exam_id = r.exam_id
        GROUP BY e.exam_id, e.name
        ORDER BY completion_rate DESC
        """
        
        rows = db.conn.execute(sql).fetchall()
        
        stats = []
        for row in rows:
            stats.append({
                "exam_id": row[0],
                "exam_name": row[1],
                "total_tasks": row[2],
                "completed_tasks": row[3],
                "completion_rate": row[4] or 0
            })
        
        logger.debug(f"成功获取{len(stats)}个试卷的OCR完成情况")
        return stats
        
    except Exception as e:
        logger.error(f"获取OCR完成情况统计失败: {e}", exc_info=True)
        return []
    finally:
        db.close()


def get_grading_status_stats(exam_id: str) -> Dict[str, Any]:
    """
    获取指定试卷的原始分数数据，不做任何统计。
    只返回：考试基本信息、学生总数、所有学生的student_id/secret_code/总分、每个学生的各题得分、所有题目的得分列表。
    """
    logger.debug(f"开始获取试卷{exam_id}的原始分数数据")
    db = _get_db()
    try:
        # 基础信息
        exam_info = db.conn.execute(
            "SELECT name, total_score FROM exams WHERE exam_id = ?",
            (exam_id,)
        ).fetchone()
        if not exam_info:
            logger.warning(f"试卷{exam_id}不存在")
            return {}
        exam_name, total_score = exam_info
        # 学生总数
        student_count = db.conn.execute(
            "SELECT COUNT(*) FROM students WHERE exam_id = ?",
            (exam_id,)
        ).fetchone()[0]
        # 查询所有学生id、密号
        students_raw = db.conn.execute(
            "SELECT id, secret_code FROM students WHERE exam_id = ?",
            (exam_id,)
        ).fetchall()
        students = []
        for sid, secret_code in students_raw:
            # 查询该学生所有题目的得分
            scores = db.conn.execute(
                "SELECT question_id, score FROM results WHERE exam_id = ? AND student_id = ?",
                (exam_id, sid)
            ).fetchall()
            score_dict = {q: s for q, s in scores if s is not None}
            total_score_student = sum(score_dict.values()) if score_dict else 0
            students.append({
                "student_id": sid,
                "secret_code": secret_code,
                "total_score": total_score_student,
                "scores": score_dict
            })
        # 查询所有题目id
        question_ids = db.conn.execute(
            "SELECT question_id FROM questions WHERE exam_id = ?",
            (exam_id,)
        ).fetchall()
        questions = []
        for (qid,) in question_ids:
            # 查询该题所有学生得分
            q_scores = db.conn.execute(
                "SELECT score FROM results WHERE exam_id = ? AND question_id = ? AND score IS NOT NULL",
                (exam_id, qid)
            ).fetchall()
            questions.append({
                "question_id": qid,
                "scores": [row[0] for row in q_scores]
            })
        return {
            "exam_id": exam_id,
            "exam_name": exam_name,
            "total_score": total_score,
            "student_count": student_count,
            "students": students,
            "questions": questions
        }
    except Exception as e:
        logger.error(f"获取试卷{exam_id}原始分数数据失败: {e}", exc_info=True)
        return {}
    finally:
        db.close()


def get_students_by_score_range(exam_id: str, min_score: float, max_score: float, offset: int = 0, limit: int = 20) -> dict:
    """
    查询指定考试、分数区间内的学生密号和总分，支持分页。
    Args:
        exam_id: 试卷ID
        min_score: 区间下限
        max_score: 区间上限
        offset: 分页偏移量
        limit: 每页数量
    Returns:
        dict: {"total": 总人数, "students": [{"secret_code":..., "total_score":...}, ...]}
    """
    db = _get_db()
    try:
        # 查询总人数
        total = db.conn.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT student_id, SUM(score) as total_score
                FROM results
                WHERE exam_id = ? AND score IS NOT NULL
                GROUP BY student_id
                HAVING total_score >= ? AND total_score <= ?
            )
            """,
            (exam_id, min_score, max_score)
        ).fetchone()[0]
        # 查询当前页学生
        rows = db.conn.execute(
            """
            SELECT s.secret_code, r.total_score
            FROM students s
            JOIN (
                SELECT student_id, SUM(score) as total_score
                FROM results
                WHERE exam_id = ? AND score IS NOT NULL
                GROUP BY student_id
                HAVING total_score >= ? AND total_score <= ?
            ) r ON s.id = r.student_id
            ORDER BY r.total_score DESC
            LIMIT ? OFFSET ?
            """,
            (exam_id, min_score, max_score, limit, offset)
        ).fetchall()
        students = [{"secret_code": row[0], "total_score": round(row[1], 2)} for row in rows]
        return {"total": total, "students": students}
    except Exception as e:
        logger.error(f"获取分数区间学生失败: {e}", exc_info=True)
        return {"total": 0, "students": []}
    finally:
        db.close()


def get_item_score_pairs(exam_id: str) -> list[dict]:
    """
    获取指定试卷下所有考生每题的人工分与AI分对比。
    返回: List[Dict]，每个dict包含 exam_id, secret_code, question_id, manual_score, ai_score
    以results为主，manual_score为manual_scores中以results.question_id为前缀且score_type='single'的分数之和。
    """
    logger.debug(f"开始获取试卷{exam_id}的逐题分数对比数据（聚合小题分数）")
    db = _get_db()
    try:
        sql = '''
        SELECT 
            r.exam_id, 
            s.secret_code,
            r.question_id, 
            (
                SELECT SUM(ms.score) FROM manual_scores ms
                WHERE ms.exam_id = r.exam_id
                  AND ms.secret_code = s.secret_code
                  AND ms.score_type = 'single'
                  AND ms.question_id LIKE CAST(r.question_id AS TEXT) || '%'
            ) as manual_score,
            r.score as ai_score
        FROM results r
        LEFT JOIN students s ON r.exam_id = s.exam_id AND r.student_id = s.id
        WHERE r.exam_id = ?
        '''
        rows = db.conn.execute(sql, (exam_id,)).fetchall()
        result = []
        for row in rows:
            result.append({
                "exam_id": row[0],
                "secret_code": row[1],
                "question_id": str(row[2]),
                "manual_score": row[3],
                "ai_score": row[4]
            })
        logger.info(f"成功获取试卷{exam_id}的逐题分数对比数据（聚合小题分数），共{len(result)}条")
        return result
    except Exception as e:
        logger.error(f"获取试卷{exam_id}逐题分数对比数据失败: {e}", exc_info=True)
        return []
    finally:
        db.close()




# ==================== 质量对比功能（标准大厂架构）====================

def get_quality_comparison_data_fast(
    exam_id: str,
    comparison_type: Optional[str] = None,
    compare_flags: Optional[List[int]] = None,
    question_ids: Optional[List[int]] = None,
    secret_codes: Optional[List[str]] = None,
    page: int = 1,
    page_size: int = 20,
    order_by: str = "secret_code",
    order_desc: bool = False,
    custom_threshold: Optional[float] = None
) -> Dict[str, Any]:
    """
    快速获取质量对比分页数据（标准大厂数据流架构）
    分离统计计算，专注分页查询性能
    
    Args:
        exam_id: 试卷ID
        comparison_type: 对比类型 ('total' 或 'item')
        compare_flags: 对比标志筛选
        question_ids: 题目ID筛选
        secret_codes: 学号筛选
        page: 页码
        page_size: 每页大小
        order_by: 排序字段
        order_desc: 是否降序
        custom_threshold: 自定义对比阈值（如果提供，将覆盖默认的动态阈值）
        
    Returns:
        分页数据和统计信息
    """
    logger.debug(f"快速获取试卷{exam_id}的质量对比数据，类型={comparison_type}, 页码={page}, 自定义阈值={custom_threshold}")
    
    from db.question_repo import list_questions_by_exam
    from utils.text_utils import calculate_dynamic_thresholds
    
    db = _get_db()
    try:
        # 获取试卷题目信息并计算阈值
        questions = list_questions_by_exam(exam_id)
        total_threshold, item_thresholds = calculate_dynamic_thresholds(questions, custom_threshold=custom_threshold)
        
        # 根据comparison_type构建不同的查询
        if comparison_type == "total":
            base_sql, base_params = _build_total_comparison_sql(exam_id, total_threshold)
        elif comparison_type == "item":
            # 传递 custom_threshold 给 _build_item_comparison_sql
            base_sql, base_params = _build_item_comparison_sql(exam_id, item_thresholds, custom_threshold)
        else:
            # 默认返回空结果
            return {
                "items": [],
                "pagination": {
                    "current_page": page,
                    "page_size": page_size,
                    "total_records": 0,
                    "total_pages": 0,
                    "has_next": False,
                    "has_prev": False
                }
            }
        
        # 构建筛选条件
        where_conditions = ["manual_score IS NOT NULL AND ai_score IS NOT NULL"]
        filter_where, filter_params = _build_filter_conditions(compare_flags, question_ids, secret_codes)
        
        if filter_where:
            where_conditions.append(filter_where.replace("WHERE ", ""))
        
        where_clause = f"WHERE {' AND '.join(where_conditions)}" if where_conditions else ""
        
        # 构建排序
        order_field_map = {
            "secret_code": "secret_code",
            "question_id": "question_id", 
            "diff_abs": "score_diff"
        }
        order_field = order_field_map.get(order_by, "secret_code")
        order_direction = "DESC" if order_desc else "ASC"
        order_clause = f"ORDER BY {order_field} {order_direction}"
        
        # 构建完整的查询SQL
        full_sql = f"SELECT * FROM ({base_sql}) filtered_data {where_clause} {order_clause}"
        full_params = base_params + filter_params
        
        # 计算分页
        offset = (page - 1) * page_size
        
        # 获取分页数据（多取1条判断是否有下一页）
        paged_sql = f"{full_sql} LIMIT ? OFFSET ?"
        paged_params = full_params + [page_size + 1, offset]
        
        rows = db.conn.execute(paged_sql, paged_params).fetchall()
        
        # 处理分页逻辑
        has_next = len(rows) > page_size
        if has_next:
            rows = rows[:-1]  # 移除多取的那条
            
        items = []
        for row in rows:
            items.append({
                "exam_id": row[0],
                "secret_code": row[1],
                "question_id": row[2],
                "manual_score": row[3],
                "ai_score": row[4],
                "absent": row[5],
                "score_diff": row[6],
                "threshold": row[7],
                "compare_flag": row[8],
                "comparison_type": row[9]
            })
        
        # 智能分页：第一页计算总数，后续页快速模式
        if page == 1:
            # 计算总记录数
            count_sql = f"SELECT COUNT(*) FROM ({base_sql}) filtered_data {where_clause}"
            total_records = db.conn.execute(count_sql, base_params + filter_params).fetchone()[0]
            total_pages = (total_records + page_size - 1) // page_size
        else:
            # 后续页：快速模式，跳过计数
            total_records = -1
            total_pages = -1
        
        result = {
            "items": items,
            "pagination": {
                "current_page": page,
                "page_size": page_size,
                "total_records": total_records,
                "total_pages": total_pages,
                "has_next": has_next,
                "has_prev": page > 1
            }
        }
        
        logger.info(f"快速获取试卷{exam_id}的质量对比数据成功，当前页{page}，返回{len(items)}条")
        return result
        
    except Exception as e:
        logger.error(f"快速获取试卷{exam_id}质量对比数据失败: {e}", exc_info=True)
        raise
    finally:
        db.close()


def get_quality_comparison_global_stats(
    exam_id: str, 
    compare_flag: Optional[int] = None, 
    question_id: Optional[int] = None,
    custom_threshold: Optional[float] = None
) -> Dict[str, Any]:
    """
    获取质量对比全局统计信息（高性能版）
    复用分页查询的SQL组件，通过单次查询获取所有统计数据
    
    Args:
        exam_id: 试卷ID
        compare_flag: 可选的对比标志筛选 (0-5)
        question_id: 可选的题目ID筛选
        custom_threshold: 自定义阈值（如果提供，将覆盖默认的动态阈值）
        
    Returns:
        全局统计信息，包含详细分组数据
    """
    logger.debug(f"获取试卷{exam_id}的质量对比全局统计，筛选条件: compare_flag={compare_flag}, question_id={question_id}, custom_threshold={custom_threshold}")
    
    from db.question_repo import list_questions_by_exam
    from utils.text_utils import calculate_dynamic_thresholds
    
    db = _get_db()
    try:
        # 获取试卷题目信息并计算阈值
        questions = list_questions_by_exam(exam_id)
        total_threshold, item_thresholds = calculate_dynamic_thresholds(questions, custom_threshold=custom_threshold)
        
        # 使用复用的SQL组件构建查询
        total_base_sql, total_params = _build_total_comparison_sql(exam_id, total_threshold)
        item_base_sql, item_params = _build_item_comparison_sql(exam_id, item_thresholds, custom_threshold)

        
        # 复用_build_filter_conditions函数构建筛选条件
        compare_flags = [compare_flag] if compare_flag is not None else None
        question_ids = [question_id] if question_id is not None else None
        filter_where, filter_params = _build_filter_conditions(compare_flags, question_ids, None)
        
        # 转换为AND子句格式
        filter_where_clause = ""
        if filter_where:
            filter_where_clause = f"AND {filter_where.replace('WHERE ', '')}"
        
        # 高性能优化：使用单次查询获取所有统计数据，避免重复执行相同的子查询
        combined_sql = f"""
        WITH total_data AS (
            {total_base_sql}
        ),
        item_data AS (
            {item_base_sql}
        ),
        total_stats AS (
            SELECT 
                'total' as type,
                NULL as question_id,
                COUNT(*) as total_count,
                COUNT(CASE WHEN compare_flag = 1 THEN 1 END) as match_count,
                COUNT(CASE WHEN compare_flag = 0 THEN 1 END) as mismatch_count,
                COUNT(CASE WHEN compare_flag = 2 THEN 1 END) as threshold_count,
                COUNT(CASE WHEN compare_flag = 3 THEN 1 END) as absent_count,
                0 as high_quality_count,
                0 as reward_count
            FROM total_data
            WHERE manual_score IS NOT NULL AND ai_score IS NOT NULL {filter_where_clause}
        ),
        item_stats AS (
            SELECT 
                'item' as type,
                NULL as question_id,
                COUNT(*) as total_count,
                COUNT(CASE WHEN compare_flag = 1 THEN 1 END) as match_count,
                COUNT(CASE WHEN compare_flag = 0 THEN 1 END) as mismatch_count,
                COUNT(CASE WHEN compare_flag = 2 THEN 1 END) as threshold_count,
                COUNT(CASE WHEN compare_flag = 3 THEN 1 END) as absent_count,
                COUNT(CASE WHEN compare_flag = 4 THEN 1 END) as high_quality_count,
                COUNT(CASE WHEN compare_flag = 5 THEN 1 END) as reward_count
            FROM item_data
            WHERE manual_score IS NOT NULL AND ai_score IS NOT NULL {filter_where_clause}
        ),
        item_by_question_stats AS (
            SELECT 
                'item_by_question' as type,
                question_id,
                COUNT(*) as total_count,
                COUNT(CASE WHEN compare_flag = 1 THEN 1 END) as match_count,
                COUNT(CASE WHEN compare_flag = 0 THEN 1 END) as mismatch_count,
                COUNT(CASE WHEN compare_flag = 2 THEN 1 END) as threshold_count,
                COUNT(CASE WHEN compare_flag = 3 THEN 1 END) as absent_count,
                COUNT(CASE WHEN compare_flag = 4 THEN 1 END) as high_quality_count,
                COUNT(CASE WHEN compare_flag = 5 THEN 1 END) as reward_count
            FROM item_data
            WHERE manual_score IS NOT NULL AND ai_score IS NOT NULL {filter_where_clause}
            GROUP BY question_id
        )
        SELECT * FROM total_stats
        UNION ALL
        SELECT * FROM item_stats
        UNION ALL
        SELECT * FROM item_by_question_stats
        ORDER BY type, question_id
        """
        
        # 执行单次查询获取所有数据
        all_params = total_params + item_params + filter_params * 3  # 每个子查询都需要筛选参数
        all_rows = db.conn.execute(combined_sql, all_params).fetchall()
        
        # 解析查询结果
        total_stats = None
        item_stats = None
        item_by_question_rows = []
        
        for row in all_rows:
            if row[0] == 'total':
                total_stats = row[2:]  # 跳过type和question_id
            elif row[0] == 'item' and row[1] is None:
                item_stats = row[2:]   # 跳过type和question_id
            elif row[0] == 'item_by_question':
                item_by_question_rows.append(row[1:])  # 跳过type，保留question_id
        
        # 组织统计结果 - 简化版本，移除不必要的增强统计逻辑
        def build_stats_dict(stats_row):
            """构建统计字典的辅助函数"""
            total_count = stats_row[0] or 0
            match_count = stats_row[1] or 0
            mismatch_count = stats_row[2] or 0
            threshold_count = stats_row[3] or 0
            absent_count = stats_row[4] or 0
            high_quality_count = stats_row[5] or 0 if len(stats_row) > 5 else 0
            reward_count = stats_row[6] or 0 if len(stats_row) > 6 else 0
            
            return {
                "total_count": total_count,
                "match_count": match_count,
                "mismatch_count": mismatch_count,
                "threshold_count": threshold_count,
                "anomaly_count": absent_count,  # 修复：统一使用anomaly_count字段名
                "high_quality_count": high_quality_count,
                "reward_count": reward_count,
                "match_rate": round(match_count / total_count * 100, 2) if total_count > 0 else 0.0,
                "mismatch_rate": round(mismatch_count / total_count * 100, 2) if total_count > 0 else 0.0,
                "threshold_rate": round(threshold_count / total_count * 100, 2) if total_count > 0 else 0.0,
                "anomaly_rate": round(absent_count / total_count * 100, 2) if total_count > 0 else 0.0,
                "high_quality_rate": round(high_quality_count / total_count * 100, 2) if total_count > 0 else 0.0,
                "reward_rate": round(reward_count / total_count * 100, 2) if total_count > 0 else 0.0
            }
        
        total_stats_dict = build_stats_dict(total_stats)
        item_stats_dict = build_stats_dict(item_stats)
        
        # 构建按题号分组的统计
        question_stats = {}
        for row in item_by_question_rows:
            question_id = row[0]
            stats_dict = build_stats_dict(row)
            # 统一字段名：absent_count -> anomaly_count
            stats_dict["anomaly_count"] = stats_dict.pop("absent_count", 0)
            question_stats[str(question_id)] = stats_dict
        
        # 简化的返回结构 - 移除复杂的增强统计逻辑
        result = {
            # 基础统计信息
            "total_records": item_stats_dict["total_count"],
            "comparison_type_stats": {
                "total": total_stats_dict,
                "item": item_stats_dict
            },
            # 标志统计（使用逐题统计）
            "flag_stats": {
                "0": item_stats_dict["mismatch_count"],
                "1": item_stats_dict["match_count"],
                "2": item_stats_dict["threshold_count"],
                "3": item_stats_dict["anomaly_count"],
                "4": item_stats_dict["high_quality_count"],
                "5": item_stats_dict["reward_count"]
            },
            # 标志比率（使用逐题统计）
            "flag_rates": {
                "0": item_stats_dict["mismatch_rate"],
                "1": item_stats_dict["match_rate"],
                "2": item_stats_dict["threshold_rate"],
                "3": item_stats_dict["anomaly_rate"],
                "4": item_stats_dict["high_quality_rate"],
                "5": item_stats_dict["reward_rate"]
            },
            # 按题号分组的详细统计
            "question_stats": question_stats
        }
        
        logger.debug(f"获取试卷{exam_id}的全局统计完成，总记录数: {result['total_records']}")
        return result
        
    except Exception as e:
        logger.error(f"获取试卷{exam_id}的全局统计失败: {e}", exc_info=True)
        return {
            "total_records": 0,
            "comparison_type_stats": {"total": {}, "item": {}},
            "flag_stats": {"0": 0, "1": 0, "2": 0, "3": 0, "4": 0, "5": 0},
            "flag_rates": {"0": 0.0, "1": 0.0, "2": 0.0, "3": 0.0, "4": 0.0, "5": 0.0},
            "question_stats": {}
        }
    finally:
        db.close()


def get_quality_comparison_export_rows(
    exam_id: str,
    comparison_type: Optional[str] = None,
    compare_flags: Optional[List[int]] = None,
    question_ids: Optional[List[int]] = None,
    secret_codes: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    获取用于导出的质量对比数据（不分页，按筛选条件返回全量行）
    
    Args:
        exam_id: 试卷ID
        comparison_type: 对比类型
        compare_flags: 对比标志筛选
        question_ids: 题目ID筛选
        secret_codes: 学号筛选
        
    Returns:
        导出数据列表
    """
    logger.debug(f"导出质量对比数据: exam_id={exam_id}, type={comparison_type}")

    from db.question_repo import list_questions_by_exam
    from utils.text_utils import calculate_dynamic_thresholds

    db = _get_db()
    try:
        # 计算阈值
        questions = list_questions_by_exam(exam_id)
        total_threshold, item_thresholds = calculate_dynamic_thresholds(questions)

        # 根据comparison_type构建查询（导出版，包含mh字段）
        if comparison_type == "total":
            base_sql, base_params = _build_export_comparison_sql(exam_id, total_threshold, "total")
        elif comparison_type == "item":
            base_sql, base_params = _build_export_comparison_sql(exam_id, item_thresholds, "item")
        else:
            return []

        # 构建筛选条件
        where_conditions = ["manual_score IS NOT NULL AND ai_score IS NOT NULL"]
        filter_where, filter_params = _build_filter_conditions(compare_flags, question_ids, secret_codes)
        
        if filter_where:
            where_conditions.append(filter_where.replace("WHERE ", ""))

        where_clause = f"WHERE {' AND '.join(where_conditions)}" if where_conditions else ""
        full_sql = f"SELECT * FROM ({base_sql}) filtered {where_clause}"
        full_params = base_params + filter_params

        rows = db.conn.execute(full_sql, full_params).fetchall()
        
        # 根据 comparison_type 动态调整映射
        # 字段顺序（total）：exam_id, secret_code, mh, manual_score, ai_score, absent, score_diff, threshold, compare_flag, comparison_type
        # 字段顺序（item）：exam_id, secret_code, mh, question_id, manual_score, ai_score, grader_comment, absent(NULL), score_diff, threshold, compare_flag, comparison_type
        if comparison_type == "total":
            result = [
                {
                    "ksh": row[1],
                    "mh": row[2],
                    "人工分数": row[3],
                    "ai分数": row[4],
                    "分差": row[6]
                } for row in rows
            ]
        else:  # item
            result = [
                {
                    "ksh": row[1],
                    "mh": row[2],
                    "题号": row[3],
                    "人工分数": row[4],
                    "ai分数": row[5],
                    "分差": row[8],
                    "评分理由": row[6],
                } for row in rows
            ]

        logger.info(f"导出质量对比数据获取成功，exam_id={exam_id}, type={comparison_type}, 行数={len(result)}")
        return result
    except Exception as e:
        logger.error(f"导出质量对比数据获取失败: {e}", exc_info=True)
        return []
    finally:
        db.close()

# ==================== 内部辅助函数 ====================

def _get_db() -> DatabaseManager:
    """获取数据库管理器实例"""
    return DatabaseManager(DB_PATH)

# ==================== SQL构建辅助函数 ====================

def _build_export_comparison_sql(exam_id: str, thresholds: Any, comparison_type: str) -> Tuple[str, List[Any]]:
    """
    构建用于导出的SQL查询（总分/逐题），增加mh字段
    """
    if comparison_type == "total":
        compare_flag_case_sql = _build_total_compare_flag_case_sql(thresholds)
        sql = f'''
        SELECT 
            d.exam_id,
            d.secret_code,
            d.mh,
            d.manual_score,
            d.ai_score,
            d.absent,
            ABS(d.manual_score - d.ai_score) as score_diff,
            {thresholds} as threshold,
            ({compare_flag_case_sql}) as compare_flag,
            'total' as comparison_type
        FROM (
            SELECT 
                ms.exam_id, 
                ms.secret_code, 
                ms.mh,
                ms.total_score as manual_score, 
                s.total_score as ai_score, 
                ms.absent
            FROM manual_students ms
            LEFT JOIN students s ON ms.exam_id = s.exam_id AND ms.secret_code = s.secret_code
            WHERE ms.exam_id = ?
        ) d
        '''
        return sql, [exam_id]
    else:
        threshold_case_sql = _build_threshold_case_sql(thresholds)
        compare_flag_case_sql = _build_compare_flag_case_sql(threshold_case_sql, "question_score")
        sql = f'''
        SELECT 
            d.exam_id,
            d.secret_code,
            d.mh,
            d.question_id,
            d.manual_score,
            d.ai_score,
            d.grader_comment,
            NULL as absent,
            ABS(d.manual_score - d.ai_score) as score_diff,
            ({threshold_case_sql}) as threshold,
            ({compare_flag_case_sql}) as compare_flag,
            'item' as comparison_type
        FROM (
            SELECT 
                r.exam_id, 
                s.secret_code,
                ms.mh,
                r.question_id, 
                COALESCE(ms_agg.manual_score, 0) as manual_score,
                r.score as ai_score,
                r.grader_comment as grader_comment,
                q.score as question_score
            FROM results r
            LEFT JOIN students s ON r.exam_id = s.exam_id AND r.student_id = s.id
            LEFT JOIN questions q ON r.exam_id = q.exam_id AND r.question_id = q.question_id
            LEFT JOIN manual_students ms ON r.exam_id = ms.exam_id AND s.secret_code = ms.secret_code
            LEFT JOIN (
                SELECT 
                    exam_id,
                    secret_code,
                    CAST(SUBSTR(question_id, 1, INSTR(question_id || '.', '.') - 1) AS INTEGER) as base_question_id,
                    SUM(score) as manual_score
                FROM manual_scores 
                WHERE exam_id = ? AND score_type = 'single'
                GROUP BY exam_id, secret_code, base_question_id
            ) ms_agg ON r.exam_id = ms_agg.exam_id 
                     AND s.secret_code = ms_agg.secret_code 
                     AND r.question_id = ms_agg.base_question_id
            WHERE r.exam_id = ?
        ) d
        '''
        return sql, [exam_id, exam_id]

def _build_threshold_case_sql(item_thresholds: Dict[int, float]) -> str:
    """
    构建动态阈值的CASE语句
    
    Args:
        item_thresholds: 题目ID到阈值的映射
        
    Returns:
        CASE语句字符串
    """
    threshold_cases = []
    for qid, threshold in item_thresholds.items():
        threshold_cases.append(f"WHEN question_id = {qid} THEN {threshold}")
    
    # 修复：当没有阈值条件时，直接返回默认值，避免SQL语法错误
    if not threshold_cases:
        return "1.0"
    
    return "CASE " + " ".join(threshold_cases) + " ELSE 1.0 END"


def _build_compare_flag_case_sql(
    threshold_case_sql: str, 
    question_score_sql: str = "1.0",
    custom_threshold: Optional[float] = None
) -> str:
    """
    构建对比标志的CASE语句（逐题统计用，6类别）
    
    Args:
        threshold_case_sql: 阈值CASE语句
        question_score_sql: 题目总分SQL表达式，用于计算高质量阈值
        custom_threshold: 可选的自定义阈值，用于替代硬编码的3.0和6.0
        
    Returns:
        对比标志CASE语句字符串
        
    Compare flags:
        0: 不一致 (超出阈值)
        1: 完全一致 (分数相等)
        2: 阈值内 (分差<=1 或 分差<=custom_threshold)
        3: AI有分人工无分
        4: 高质量 (人工分数≠0且AI分数≠0，分差在(1,总分1/3)区间 或 分差在(custom_threshold, custom_threshold*2)区间)
        5: 奖励分 (AI分数=0，人工分数≤3 或 人工分数≤custom_threshold)
    """
    # 确定阈值数值
    threshold_val = custom_threshold if custom_threshold is not None else 3.0
    # 高质量判断的上限，这里简单设为阈值的2倍，或者保留原有的6.0（如果custom_threshold=3.0）
    high_quality_upper = threshold_val * 2 if custom_threshold is not None else 6.0
    
    # 动态构建SQL
    return f"""
    CASE 
        WHEN ai_score = 0 AND manual_score > 0 AND manual_score <= {threshold_val} THEN 5
        WHEN manual_score = 0 AND ai_score > 0 AND ai_score <= {threshold_val} THEN 5
        WHEN ABS(manual_score - ai_score) = 0 THEN 1
        WHEN ABS(manual_score - ai_score) > 0 AND ABS(manual_score - ai_score) <= {threshold_val} THEN 2
        WHEN manual_score > 0 AND ai_score > 0 AND ABS(manual_score - ai_score) > {threshold_val} AND ABS(manual_score - ai_score) <= {high_quality_upper} THEN 4
        WHEN manual_score = 0 AND ai_score > 0 THEN 3
        ELSE 0
    END
    """


def _build_total_compare_flag_case_sql(total_threshold: float) -> str:
    """
    构建总分对比标志的CASE语句（总分统计用，4类别）
    
    Args:
        total_threshold: 总分阈值（题目数×1）
        
    Returns:
        总分对比标志CASE语句字符串
        
    Total Compare flags (4类别):
        0: 不一致 (分差超出总分阈值)
        1: 完全一致 (分数相等)
        2: 阈值内 (分差≤总分阈值，即题目数×1)
        3: 异常 (AI有分人工无分)
    """
    return f"""
    CASE 
        WHEN ABS(manual_score - ai_score) = 0 THEN 1
        WHEN ABS(manual_score - ai_score) > 0 AND ABS(manual_score - ai_score) <= {total_threshold} THEN 2
        WHEN manual_score = 0 AND ai_score > 0 THEN 3
        ELSE 0
    END
    """


def _build_total_comparison_sql(exam_id: str, total_threshold: float) -> Tuple[str, List[Any]]:
    """
    构建总分对比SQL查询
    
    Args:
        exam_id: 试卷ID
        total_threshold: 总分阈值（题目数×1）
        
    Returns:
        SQL查询字符串和参数列表
    """
    # 对于总分对比，使用专门的4类别compare_flag逻辑
    compare_flag_case_sql = _build_total_compare_flag_case_sql(total_threshold)
    
    sql = f"""
    SELECT 
        exam_id,
        secret_code,
        NULL as question_id,
        manual_score,
        ai_score,
        absent,
        ABS(manual_score - ai_score) as score_diff,
        {total_threshold} as threshold,
        ({compare_flag_case_sql}) as compare_flag,
        'total' as comparison_type
    FROM (
        SELECT 
            ms.exam_id, 
            ms.secret_code, 
            ms.total_score as manual_score, 
            s.total_score as ai_score, 
            ms.absent
        FROM manual_students ms
        LEFT JOIN students s ON ms.exam_id = s.exam_id AND ms.secret_code = s.secret_code
        WHERE ms.exam_id = ?
    ) total_data
    """
    return sql, [exam_id]


def _build_item_comparison_sql(exam_id: str, item_thresholds: Dict[int, float], custom_threshold: Optional[float] = None) -> Tuple[str, List[Any]]:
    """
    构建逐题对比SQL查询（使用JOIN优化性能）
    
    Args:
        exam_id: 试卷ID
        item_thresholds: 题目阈值映射
        custom_threshold: 自定义阈值
        
    Returns:
        SQL查询字符串和参数列表
    """
    threshold_case_sql = _build_threshold_case_sql(item_thresholds)
    compare_flag_case_sql = _build_compare_flag_case_sql(threshold_case_sql, "question_score", custom_threshold)
    
    sql = f"""
    SELECT 
        exam_id,
        secret_code,
        question_id,
        manual_score,
        ai_score,
        NULL as absent,
        ABS(manual_score - ai_score) as score_diff,
        ({threshold_case_sql}) as threshold,
        ({compare_flag_case_sql}) as compare_flag,
        'item' as comparison_type
    FROM (
        SELECT 
            r.exam_id, 
            s.secret_code,
            r.question_id, 
            COALESCE(ms_agg.manual_score, 0) as manual_score,
            r.score as ai_score,
            q.score as question_score
        FROM results r
        LEFT JOIN students s ON r.exam_id = s.exam_id AND r.student_id = s.id
        LEFT JOIN questions q ON r.exam_id = q.exam_id AND r.question_id = q.question_id
        LEFT JOIN (
            SELECT 
                exam_id,
                secret_code,
                CAST(SUBSTR(question_id, 1, INSTR(question_id || '.', '.') - 1) AS INTEGER) as base_question_id,
                SUM(score) as manual_score
            FROM manual_scores 
            WHERE exam_id = ? AND score_type = 'single'
            GROUP BY exam_id, secret_code, base_question_id
        ) ms_agg ON r.exam_id = ms_agg.exam_id 
                 AND s.secret_code = ms_agg.secret_code 
                 AND r.question_id = ms_agg.base_question_id
        WHERE r.exam_id = ?
    ) item_data
    """
    return sql, [exam_id, exam_id]


def _build_filter_conditions(
    compare_flags: Optional[List[int]] = None,
    question_ids: Optional[List[int]] = None,
    secret_codes: Optional[List[str]] = None
) -> Tuple[str, List[Any]]:
    """
    构建通用的筛选条件WHERE子句
    
    Args:
        compare_flags: 对比标志筛选
        question_ids: 题目ID筛选
        secret_codes: 学号筛选
        
    Returns:
        WHERE子句字符串和参数列表
    """
    conditions = []
    params = []
    
    if compare_flags:
        flag_placeholders = ",".join("?" for _ in compare_flags)
        conditions.append(f"compare_flag IN ({flag_placeholders})")
        params.extend(compare_flags)
    
    if question_ids:
        qid_placeholders = ",".join("?" for _ in question_ids)
        conditions.append(f"question_id IN ({qid_placeholders})")
        params.extend(question_ids)
        
    if secret_codes:
        code_placeholders = ",".join("?" for _ in secret_codes)
        conditions.append(f"secret_code IN ({code_placeholders})")
        params.extend(secret_codes)
    
    if conditions:
        return f"WHERE {' AND '.join(conditions)}", params
    else:
        return "", []


