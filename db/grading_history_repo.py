"""grading_history_repo.py
阅卷历史记录相关操作。
"""
from __future__ import annotations
from typing import List, Optional
import logging
from datetime import datetime

from .manager import DatabaseManager
from . import DB_PATH
from schemas import GradingHistory

__all__ = [
    "record_grading_operation",
    "get_grading_history",
    "get_user_grading_history",
    "get_question_grading_history",
]

logger = logging.getLogger(__name__)


# ==================== Backend API 客户端相关 ====================

def get_grading_history(
    exam_id: str,
    student_id: Optional[int] = None,
    question_id: Optional[int] = None,
    limit: int = 100,
) -> List[GradingHistory]:
    """
    获取阅卷历史记录
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID（可选）
        question_id: 题目ID（可选）
        limit: 限制返回数量
        
    Returns:
        阅卷历史记录列表
    """
    logger.debug(f"获取阅卷历史: E{exam_id}, S{student_id}, Q{question_id}")
    
    conditions = ["exam_id = ?"]
    params = [exam_id]
    
    if student_id is not None:
        conditions.append("student_id = ?")
        params.append(student_id)
    
    if question_id is not None:
        conditions.append("question_id = ?")
        params.append(question_id)
    
    sql = f"""
    SELECT id, exam_id, student_id, question_id, user_id, operation_type,
           old_value, new_value, old_score, new_score, operation_timestamp
    FROM grading_history
    WHERE {' AND '.join(conditions)}
    ORDER BY operation_timestamp DESC
    LIMIT ?
    """
    
    params.append(limit)
    
    db = _get_db()
    try:
        rows = db.conn.execute(sql, params).fetchall()
        
        history_list = []
        for row in rows:
            history_list.append(GradingHistory(
                id=row[0],
                exam_id=row[1],
                student_id=row[2],
                question_id=row[3],
                user_id=row[4],
                operation_type=row[5],
                old_value=row[6],
                new_value=row[7],
                old_score=row[8],
                new_score=row[9],
                operation_timestamp=datetime.fromisoformat(row[10]) if row[10] else None,
            ))
        
        logger.debug(f"获取到 {len(history_list)} 条阅卷历史记录")
        return history_list
    
    except Exception as e:
        logger.error(f"获取阅卷历史失败: E{exam_id}, 错误: {e}", exc_info=True)
        return []
    finally:
        db.close()


def get_user_grading_history(user_id: int, limit: int = 50) -> List[GradingHistory]:
    """
    获取指定用户的阅卷历史
    
    Args:
        user_id: 用户ID
        limit: 限制返回数量
        
    Returns:
        用户阅卷历史记录列表
    """
    logger.debug(f"获取用户阅卷历史: 用户ID {user_id}")
    
    sql = """
    SELECT id, exam_id, student_id, question_id, user_id, operation_type,
           old_value, new_value, old_score, new_score, operation_timestamp
    FROM grading_history
    WHERE user_id = ?
    ORDER BY operation_timestamp DESC
    LIMIT ?
    """
    
    db = _get_db()
    try:
        rows = db.conn.execute(sql, (user_id, limit)).fetchall()
        
        history_list = []
        for row in rows:
            history_list.append(GradingHistory(
                id=row[0],
                exam_id=row[1],
                student_id=row[2],
                question_id=row[3],
                user_id=row[4],
                operation_type=row[5],
                old_value=row[6],
                new_value=row[7],
                old_score=row[8],
                new_score=row[9],
                operation_timestamp=datetime.fromisoformat(row[10]) if row[10] else None,
            ))
        
        logger.debug(f"获取到 {len(history_list)} 条用户阅卷历史记录")
        return history_list
    
    except Exception as e:
        logger.error(f"获取用户阅卷历史失败: 用户ID {user_id}, 错误: {e}", exc_info=True)
        return []
    finally:
        db.close()


def get_question_grading_history(exam_id: str, question_id: int, limit: int = 100) -> List[GradingHistory]:
    """
    获取指定题目的阅卷历史
    
    Args:
        exam_id: 考试ID
        question_id: 题目ID
        limit: 限制返回数量
        
    Returns:
        题目阅卷历史记录列表
    """
    logger.debug(f"获取题目阅卷历史: E{exam_id}-Q{question_id}")
    
    sql = """
    SELECT id, exam_id, student_id, question_id, user_id, operation_type,
           old_value, new_value, old_score, new_score, operation_timestamp
    FROM grading_history
    WHERE exam_id = ? AND question_id = ?
    ORDER BY operation_timestamp DESC
    LIMIT ?
    """
    
    db = _get_db()
    try:
        rows = db.conn.execute(sql, (exam_id, question_id, limit)).fetchall()
        
        history_list = []
        for row in rows:
            history_list.append(GradingHistory(
                id=row[0],
                exam_id=row[1],
                student_id=row[2],
                question_id=row[3],
                user_id=row[4],
                operation_type=row[5],
                old_value=row[6],
                new_value=row[7],
                old_score=row[8],
                new_score=row[9],
                operation_timestamp=datetime.fromisoformat(row[10]) if row[10] else None,
            ))
        
        logger.debug(f"获取到 {len(history_list)} 条题目阅卷历史记录")
        return history_list
    
    except Exception as e:
        logger.error(f"获取题目阅卷历史失败: E{exam_id}-Q{question_id}, 错误: {e}", exc_info=True)
        return []
    finally:
        db.close()


def get_grading_statistics(exam_id: str) -> dict:
    """
    获取阅卷统计信息
    
    Args:
        exam_id: 考试ID
        
    Returns:
        包含统计信息的字典
    """
    logger.debug(f"获取阅卷统计: E{exam_id}")
    
    sql = """
    SELECT 
        operation_type,
        COUNT(*) as count,
        COUNT(DISTINCT user_id) as unique_users,
        COUNT(DISTINCT student_id) as unique_students
    FROM grading_history 
    WHERE exam_id = ?
    GROUP BY operation_type
    """
    
    db = _get_db()
    try:
        rows = db.conn.execute(sql, (exam_id,)).fetchall()
        
        stats = {
            "total_operations": 0,
            "operations_by_type": {},
            "unique_users": set(),
            "unique_students": set()
        }
        
        for row in rows:
            operation_type, count, unique_users, unique_students = row
            stats["operations_by_type"][operation_type] = {
                "count": count,
                "unique_users": unique_users,
                "unique_students": unique_students
            }
            stats["total_operations"] += count
        
        # 获取总的唯一用户和学生数
        total_sql = """
        SELECT 
            COUNT(DISTINCT user_id) as total_users,
            COUNT(DISTINCT student_id) as total_students
        FROM grading_history 
        WHERE exam_id = ?
        """
        
        total_row = db.conn.execute(total_sql, (exam_id,)).fetchone()
        if total_row:
            stats["total_unique_users"] = total_row[0]
            stats["total_unique_students"] = total_row[1]
        
        logger.debug(f"获取阅卷统计完成: E{exam_id}")
        return stats
    
    except Exception as e:
        logger.error(f"获取阅卷统计失败: E{exam_id}, 错误: {e}", exc_info=True)
        return {}
    finally:
        db.close()


# ==================== Core层其他操作相关 ====================

def record_grading_operation(
    exam_id: str,
    student_id: int,
    question_id: int,
    user_id: int,
    operation_type: str,
    old_value: Optional[str] = None,
    new_value: Optional[str] = None,
    old_score: Optional[float] = None,
    new_score: Optional[float] = None,
) -> bool:
    """
    记录阅卷操作历史
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
        question_id: 题目ID
        user_id: 操作用户ID
        operation_type: 操作类型 (ocr_edit, manual_grade, ai_grade, score_edit)
        old_value: 旧值（文本）
        new_value: 新值（文本）
        old_score: 旧分数
        new_score: 新分数
        
    Returns:
        记录成功返回True，失败返回False
    """
    logger.debug(f"记录阅卷操作: E{exam_id}-S{student_id}-Q{question_id}, 操作: {operation_type}")
    
    sql = """
    INSERT INTO grading_history (
        exam_id, student_id, question_id, user_id, operation_type,
        old_value, new_value, old_score, new_score
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    
    db = _get_db()
    try:
        with db.conn:
            db.conn.execute(
                sql,
                (
                    exam_id,
                    student_id,
                    question_id,
                    user_id,
                    operation_type,
                    old_value,
                    new_value,
                    old_score,
                    new_score,
                ),
            )
        
        logger.info(f"成功记录阅卷操作: E{exam_id}-S{student_id}-Q{question_id}, 操作: {operation_type}")
        return True
    
    except Exception as e:
        logger.error(f"记录阅卷操作失败: E{exam_id}-S{student_id}-Q{question_id}, 错误: {e}", exc_info=True)
        return False
    finally:
        db.close()


# ==================== 内部辅助函数 ====================

def _get_db() -> DatabaseManager:
    return DatabaseManager(DB_PATH) 