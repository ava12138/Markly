"""question_repo.py
试卷题目信息相关数据库操作。
"""
from __future__ import annotations
import logging
import json
from typing import List

from schemas import Question
from .manager import DatabaseManager
from . import DB_PATH

logger = logging.getLogger(__name__)

__all__ = [
    "list_questions_by_exam",
    "delete_questions_by_exam",
]


# ==================== Core层其他操作相关 ====================

def list_questions_by_exam(exam_id: str) -> List[Question]:
    """
    获取指定考试的所有问题，并将其作为 Question 对象返回。

    Args:
        exam_id: 考试ID。

    Returns:
        一个包含 Question 对象的列表。
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        # 显式选择需要的列，避免 `*` 带来的不确定性
        cursor.execute(
            "SELECT question_id, content, standard_answer, score, question_type, num_blanks, explanation, crop_coordinates FROM questions WHERE exam_id = ? ORDER BY question_id",
            (exam_id,)
        )
        rows = cursor.fetchall()
        
        questions = []
        for row in rows:
            questions.append(
                Question(
                    id=row[0],
                    content=row[1],
                    standard_answer=row[2],
                    score=row[3],
                    question_type=row[4],
                    num_blanks=row[5],
                    explanation=row[6],
                    crop_coordinates=json.loads(row[7]) if row[7] else {},
                )
            )
        return questions
    except Exception as e:
        logger.error(f"列出考试 '{exam_id}' 的所有问题时出错: {e}", exc_info=True)
        return []
    finally:
        db.close()


def delete_questions_by_exam(exam_id: str) -> bool:
    """
    删除指定考试的所有问题。

    Args:
        exam_id: 考试ID。

    Returns:
        如果删除成功则返回 True，否则返回 False。
    """
    db = _get_db()
    try:
        with db.conn:
            db.conn.execute("DELETE FROM questions WHERE exam_id = ?", (exam_id,))
        return True
    except Exception as e:
        logger.error(f"删除考试 '{exam_id}' 的所有问题时出错: {e}", exc_info=True)
        return False
    finally:
        db.close() 


# ==================== 内部辅助函数 ====================

def _get_db() -> DatabaseManager:
    """获取数据库连接实例。"""
    return DatabaseManager(DB_PATH) 