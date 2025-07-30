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
        
# ==================== 内部辅助函数 ====================

def _get_db() -> DatabaseManager:
    """获取数据库管理器实例"""
    return DatabaseManager(DB_PATH)




