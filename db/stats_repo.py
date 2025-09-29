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
    "get_total_score_pairs",
    "get_item_score_pairs"  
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

def get_total_score_pairs(exam_id: str) -> list[dict]:
    """
    获取指定试卷下所有考生的人工总分与AI总分对比。
    返回: List[Dict]，每个dict包含 exam_id, secret_code, manual_score, ai_score, absent
    """
    logger.debug(f"开始获取试卷{exam_id}的总分对比数据")
    db = _get_db()
    try:
        sql = '''
        SELECT ms.exam_id, ms.secret_code, ms.total_score as manual_score, s.total_score as ai_score, ms.absent
        FROM manual_students ms
        LEFT JOIN students s ON ms.exam_id = s.exam_id AND ms.secret_code = s.secret_code
        WHERE ms.exam_id = ?
        '''
        rows = db.conn.execute(sql, (exam_id,)).fetchall()
        result = []
        for row in rows:
            result.append({
                "exam_id": row[0],
                "secret_code": row[1],
                "manual_score": row[2],
                "ai_score": row[3],
                "absent": row[4]
            })
        logger.info(f"成功获取试卷{exam_id}的总分对比数据，共{len(result)}条")
        return result
    except Exception as e:
        logger.error(f"获取试卷{exam_id}总分对比数据失败: {e}", exc_info=True)
        return []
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
    order_desc: bool = False
) -> Dict[str, Any]:
    """
    快速获取质量对比分页数据（标准大厂数据流架构）
    分离统计计算，专注分页查询性能
    """
    logger.debug(f"快速获取试卷{exam_id}的质量对比数据，类型={comparison_type}, 页码={page}")
    
    from db.question_repo import list_questions_by_exam
    from utils.text_utils import calculate_dynamic_thresholds
    
    db = _get_db()
    try:
        # 获取试卷题目信息并计算阈值
        questions = list_questions_by_exam(exam_id)
        total_threshold, item_thresholds = calculate_dynamic_thresholds(questions)
        
        # 构建基础SQL和参数
        params = []
        
        # 根据comparison_type构建不同的查询
        if comparison_type == "total":
            # 只查询总分对比
            base_sql = f"""
            SELECT 
                exam_id,
                secret_code,
                NULL as question_id,
                manual_score,
                ai_score,
                absent,
                ABS(manual_score - ai_score) as score_diff,
                {total_threshold} as threshold,
                CASE 
                    WHEN manual_score = 0 AND ai_score > 0 THEN 3
                    WHEN ABS(manual_score - ai_score) = 0 THEN 1
                    WHEN ABS(manual_score - ai_score) <= {total_threshold} THEN 2
                    ELSE 0
                END as compare_flag,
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
            params.append(exam_id)
            
        elif comparison_type == "item":
            # 只查询逐题对比
            threshold_cases = []
            for qid, threshold in item_thresholds.items():
                threshold_cases.append(f"WHEN question_id = {qid} THEN {threshold}")
            threshold_case_sql = "CASE " + " ".join(threshold_cases) + " ELSE 1.0 END"
            
            base_sql = f"""
            SELECT 
                exam_id,
                secret_code,
                question_id,
                manual_score,
                ai_score,
                NULL as absent,
                ABS(manual_score - ai_score) as score_diff,
                ({threshold_case_sql}) as threshold,
                CASE 
                    WHEN manual_score = 0 AND ai_score > 0 THEN 3
                    WHEN ABS(manual_score - ai_score) = 0 THEN 1
                    WHEN ABS(manual_score - ai_score) <= ({threshold_case_sql}) THEN 2
                    ELSE 0
                END as compare_flag,
                'item' as comparison_type
            FROM (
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
                  -- 其余过滤在外层完成
            ) item_data
            """
            params.append(exam_id)
            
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
        where_conditions = []
        # 统一排除任意分数字段为NULL的记录（严格统计口径）
        where_conditions.append("manual_score IS NOT NULL AND ai_score IS NOT NULL")
        
        if compare_flags:
            flag_placeholders = ",".join("?" for _ in compare_flags)
            where_conditions.append(f"compare_flag IN ({flag_placeholders})")
            params.extend(compare_flags)
        
        if question_ids:
            qid_placeholders = ",".join("?" for _ in question_ids)
            where_conditions.append(f"question_id IN ({qid_placeholders})")
            params.extend(question_ids)
            
        if secret_codes:
            code_placeholders = ",".join("?" for _ in secret_codes)
            where_conditions.append(f"secret_code IN ({code_placeholders})")
            params.extend(secret_codes)
        
        where_clause = ""
        if where_conditions:
            where_clause = f"WHERE {' AND '.join(where_conditions)}"
        
        # 构建排序
        order_field_map = {
            "secret_code": "secret_code",
            "question_id": "question_id", 
            "diff_abs": "score_diff"
        }
        order_field = order_field_map.get(order_by, "secret_code")
        order_direction = "DESC" if order_desc else "ASC"
        order_clause = f"ORDER BY {order_field} {order_direction}"
        
        # 构建完整的查询SQL（直接分页，不计算总数）
        full_sql = f"SELECT * FROM ({base_sql}) filtered_data {where_clause} {order_clause}"
        
        # 计算分页
        offset = (page - 1) * page_size
        
        # 获取分页数据（多取1条判断是否有下一页）
        paged_sql = f"{full_sql} LIMIT ? OFFSET ?"
        paged_params = params + [page_size + 1, offset]  # 多取1条
        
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
            # 第一页：使用简化的COUNT查询，避免复杂计算
            if comparison_type == "total":
                # 总分计数：排除任一分数字段为NULL
                simple_count_sql = """
                SELECT COUNT(*) FROM (
                    SELECT ms.secret_code
                    FROM manual_students ms
                    LEFT JOIN students s ON ms.exam_id = s.exam_id AND ms.secret_code = s.secret_code
                    WHERE ms.exam_id = ?
                      AND ms.total_score IS NOT NULL
                      AND s.total_score IS NOT NULL
                ) simple_data
                """
                count_params = [exam_id]
            elif comparison_type == "item":
                # 逐题计数：排除任一分数字段为NULL
                simple_count_sql = """
                SELECT COUNT(*) FROM (
                    SELECT r.exam_id, r.question_id, s.secret_code
                    FROM results r
                    LEFT JOIN students s ON r.exam_id = s.exam_id AND r.student_id = s.id
                    WHERE r.exam_id = ?
                      AND r.score IS NOT NULL
                      AND (
                        SELECT SUM(ms.score) FROM manual_scores ms
                        WHERE ms.exam_id = r.exam_id
                          AND ms.secret_code = s.secret_code
                          AND ms.score_type = 'single'
                          AND ms.question_id LIKE CAST(r.question_id AS TEXT) || '%'
                      ) IS NOT NULL
                ) simple_data
                """
                count_params = [exam_id]
            else:
                # 默认情况
                simple_count_sql = "SELECT 0"
                count_params = []
                
            # 执行简化的计数查询
            total_records = db.conn.execute(simple_count_sql, count_params).fetchone()[0]
            total_pages = (total_records + page_size - 1) // page_size
            logger.info(f"第一页快速计数：{total_records} 条，共 {total_pages} 页")
        else:
            # 后续页：快速模式，跳过计数以提高性能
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


def get_quality_comparison_global_stats(exam_id: str) -> Dict[str, Any]:
    """
    获取质量对比全局统计信息（专门API）
    """
    logger.debug(f"获取试卷{exam_id}的质量对比全局统计")
    
    from db.question_repo import list_questions_by_exam
    from utils.text_utils import calculate_dynamic_thresholds
    
    db = _get_db()
    try:
        # 获取试卷题目信息并计算阈值
        questions = list_questions_by_exam(exam_id)
        total_threshold, item_thresholds = calculate_dynamic_thresholds(questions)
        
        # 总分比较统计
        total_sql = f"""
        SELECT 
            COUNT(*) as total_count,
            COUNT(CASE WHEN compare_flag = 1 THEN 1 END) as match_count,
            COUNT(CASE WHEN compare_flag = 0 THEN 1 END) as mismatch_count,
            COUNT(CASE WHEN compare_flag = 2 THEN 1 END) as threshold_count,
            COUNT(CASE WHEN compare_flag = 3 THEN 1 END) as absent_count
        FROM (
            SELECT 
                CASE 
                    WHEN manual_score = 0 AND ai_score > 0 THEN 3
                    WHEN ABS(manual_score - ai_score) = 0 THEN 1
                    WHEN ABS(manual_score - ai_score) <= {total_threshold} THEN 2
                    ELSE 0
                END as compare_flag
            FROM (
                SELECT 
                    ms.total_score as manual_score, 
                    s.total_score as ai_score
                FROM manual_students ms
                LEFT JOIN students s ON ms.exam_id = s.exam_id AND ms.secret_code = s.secret_code
                WHERE ms.exam_id = ?
                  AND ms.total_score IS NOT NULL
                  AND s.total_score IS NOT NULL
            )
        )
        """
        
        total_stats = db.conn.execute(total_sql, (exam_id,)).fetchone()
        
        # 逐题比较统计
        threshold_cases = []
        for qid, threshold in item_thresholds.items():
            threshold_cases.append(f"WHEN question_id = {qid} THEN {threshold}")
        threshold_case_sql = "CASE " + " ".join(threshold_cases) + " ELSE 1.0 END"
        
        item_sql = f"""
        SELECT 
            COUNT(*) as total_count,
            COUNT(CASE WHEN compare_flag = 1 THEN 1 END) as match_count,
            COUNT(CASE WHEN compare_flag = 0 THEN 1 END) as mismatch_count,
            COUNT(CASE WHEN compare_flag = 2 THEN 1 END) as threshold_count,
            COUNT(CASE WHEN compare_flag = 3 THEN 1 END) as absent_count
        FROM (
            SELECT 
                CASE 
                    WHEN manual_score = 0 AND ai_score > 0 THEN 3
                    WHEN ABS(manual_score - ai_score) = 0 THEN 1
                    WHEN ABS(manual_score - ai_score) <= ({threshold_case_sql}) THEN 2
                    ELSE 0
                END as compare_flag
            FROM (
                SELECT 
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
                  AND r.score IS NOT NULL
                  AND (
                    SELECT SUM(ms.score) FROM manual_scores ms
                    WHERE ms.exam_id = r.exam_id
                      AND ms.secret_code = s.secret_code
                      AND ms.score_type = 'single'
                      AND ms.question_id LIKE CAST(r.question_id AS TEXT) || '%'
                  ) IS NOT NULL
            )
        )
        """
        
        item_stats = db.conn.execute(item_sql, (exam_id,)).fetchone()
        
        # 组织统计结果
        def build_stats_dict(stats_row):
            total_count = stats_row[0] or 0
            match_count = stats_row[1] or 0
            mismatch_count = stats_row[2] or 0
            threshold_count = stats_row[3] or 0
            absent_count = stats_row[4] or 0
            
            return {
                "total_count": total_count,
                "match_count": match_count,
                "mismatch_count": mismatch_count,
                "threshold_count": threshold_count,
                "absent_count": absent_count,
                "match_rate": round(match_count / total_count * 100, 2) if total_count > 0 else 0.0,
                "mismatch_rate": round(mismatch_count / total_count * 100, 2) if total_count > 0 else 0.0
            }
        
        total_stats_dict = build_stats_dict(total_stats)
        item_stats_dict = build_stats_dict(item_stats)
        
        result = {
            "total_records": total_stats_dict["total_count"] + item_stats_dict["total_count"],
            "comparison_type_stats": {
                "total": total_stats_dict,
                "item": item_stats_dict
            },
            "flag_stats": {
                "0": total_stats_dict["mismatch_count"] + item_stats_dict["mismatch_count"],
                "1": total_stats_dict["match_count"] + item_stats_dict["match_count"],
                "2": total_stats_dict["threshold_count"] + item_stats_dict["threshold_count"],
                "3": total_stats_dict["absent_count"] + item_stats_dict["absent_count"]
            },
            "flag_rates": {
                "0": round((total_stats_dict["mismatch_count"] + item_stats_dict["mismatch_count"]) / (total_stats_dict["total_count"] + item_stats_dict["total_count"]) * 100, 2) if (total_stats_dict["total_count"] + item_stats_dict["total_count"]) > 0 else 0.0,
                "1": round((total_stats_dict["match_count"] + item_stats_dict["match_count"]) / (total_stats_dict["total_count"] + item_stats_dict["total_count"]) * 100, 2) if (total_stats_dict["total_count"] + item_stats_dict["total_count"]) > 0 else 0.0,
                "2": round((total_stats_dict["threshold_count"] + item_stats_dict["threshold_count"]) / (total_stats_dict["total_count"] + item_stats_dict["total_count"]) * 100, 2) if (total_stats_dict["total_count"] + item_stats_dict["total_count"]) > 0 else 0.0,
                "3": round((total_stats_dict["absent_count"] + item_stats_dict["absent_count"]) / (total_stats_dict["total_count"] + item_stats_dict["total_count"]) * 100, 2) if (total_stats_dict["total_count"] + item_stats_dict["total_count"]) > 0 else 0.0
            }
        }
        
        logger.info(f"获取试卷{exam_id}全局统计成功，总记录数={result['total_records']}")
        return result
        
    except Exception as e:
        logger.error(f"获取试卷{exam_id}全局统计失败: {e}", exc_info=True)
        raise
    finally:
        db.close()


# ==================== 内部辅助函数 ====================

def _get_db() -> DatabaseManager:
    """获取数据库管理器实例"""
    return DatabaseManager(DB_PATH)




