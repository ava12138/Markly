"""
解法空间数据库管理

负责解法空间的持久化存储和查询
"""
import json
import logging
from typing import Any, Dict, List, Optional

from db import _get_db

logger = logging.getLogger(__name__)


def save_solution_space(
    exam_id: str,
    question_id: int,
    solution_space: List[Dict[str, Any]],
) -> bool:
    """
    保存解法空间到数据库

    Args:
        exam_id: 考试ID
        question_id: 题目ID
        solution_space: 解法空间列表

    Returns:
        True if success
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute(
            """
            INSERT OR REPLACE INTO solution_spaces
            (exam_id, question_id, solution_space, created_at, updated_at)
            VALUES (?, ?, ?, datetime('now', '+8 hours'), datetime('now', '+8 hours'))
            """,
            (exam_id, question_id, json.dumps(solution_space, ensure_ascii=False))
        )
        db.conn.commit()
        logger.info(f"解法空间已保存: exam={exam_id}, question={question_id}")
        return True
    except Exception as e:
        db.conn.rollback()
        logger.error(f"保存解法空间失败: {e}")
        return False
    finally:
        db.close()


def get_solution_space(
    exam_id: str,
    question_id: int,
) -> Optional[List[Dict[str, Any]]]:
    """
    获取解法空间

    Args:
        exam_id: 考试ID
        question_id: 题目ID

    Returns:
        解法空间列表，如果没有则返回None
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute(
            """
            SELECT solution_space FROM solution_spaces
            WHERE exam_id = ? AND question_id = ?
            """,
            (exam_id, question_id)
        )
        row = cursor.fetchone()
        if row:
            return json.loads(row[0])
        return None
    except Exception as e:
        logger.error(f"获取解法空间失败: {e}")
        return None
    finally:
        db.close()


def delete_solution_space(exam_id: str, question_id: int) -> bool:
    """删除解法空间"""
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute(
            "DELETE FROM solution_spaces WHERE exam_id = ? AND question_id = ?",
            (exam_id, question_id)
        )
        db.conn.commit()
        return True
    except Exception as e:
        db.conn.rollback()
        logger.error(f"删除解法空间失败: {e}")
        return False
    finally:
        db.close()


def has_solution_space(exam_id: str, question_id: int) -> bool:
    """检查解法空间是否已存在"""
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute(
            """
            SELECT 1 FROM solution_spaces
            WHERE exam_id = ? AND question_id = ?
            """,
            (exam_id, question_id)
        )
        return cursor.fetchone() is not None
    finally:
        db.close()