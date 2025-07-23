"""student_repo.py
考生信息相关 CRUD。
"""
from __future__ import annotations
from typing import List, Dict, Optional
import logging

from .manager import DatabaseManager
from . import DB_PATH

__all__ = [
    "create_student_if_not_exists",
    "list_students",
    "get_student_by_secret_code",
    "get_student_by_id",
    "update_student_total_score",
    "get_student_total_score",
    "count_students_per_exam",
    "get_average_total_score_for_exam",
    "calculate_and_update_student_total_score",
    "batch_update_students_total_score",
]

logger = logging.getLogger(__name__)


# ==================== Backend API 客户端相关 ====================

def list_students(exam_id: str, limit: Optional[int] = None) -> List[Dict]:
    """
    列出某场考试的学生。
    可选择返回指定数量的学生。

    Args:
        exam_id (str): 考试ID。
        limit (Optional[int], optional): 需要返回的学生数量。默认为None，即返回所有学生。

    Returns:
        List[Dict]: 包含学生'id', 'secret_code'和'total_score'的字典列表。
    """
    db = _get_db()
    
    query = "SELECT id, secret_code, total_score FROM students WHERE exam_id = ? ORDER BY id"
    params = [exam_id]
    
    if limit is not None:
        query += " LIMIT ?"
        params.append(limit)
        
    rows = db.conn.execute(query, tuple(params)).fetchall()
    db.close()
    return [{"id": r[0], "secret_code": r[1], "total_score": r[2]} for r in rows]


def get_student_by_id(student_id: int) -> Optional[Dict]:
    """
    通过学生ID获取单个学生的信息。
    
    Args:
        student_id: 学生的ID。
        
    Returns:
        一个包含学生信息的字典 (id, exam_id, secret_code, total_score)，如果找不到则返回 None。
    """
    db = _get_db()
    row = db.conn.execute(
        "SELECT id, exam_id, secret_code, total_score FROM students WHERE id = ?",
        (student_id,),
    ).fetchone()
    db.close()
    if not row:
        return None
    return {"id": row[0], "exam_id": row[1], "secret_code": row[2], "total_score": row[3]}


def get_student_by_secret_code(exam_id: str, secret_code: str) -> Optional[Dict]:
    """
    通过密号获取单个学生的信息。
    
    Args:
        exam_id: 考试ID。
        secret_code: 学生的密号。
        
    Returns:
        一个包含学生信息的字典 (id, secret_code, total_score)，如果找不到则返回 None。
    """
    db = _get_db()
    row = db.conn.execute(
        "SELECT id, secret_code, total_score FROM students WHERE exam_id = ? AND secret_code = ?",
        (exam_id, secret_code),
    ).fetchone()
    db.close()
    if not row:
        return None
    return {"id": row[0], "secret_code": row[1], "total_score": row[2]}


def count_students_per_exam(exam_id: str) -> int:
    """统计指定考试的学生人数"""
    db = _get_db()
    cursor = db.conn.execute("SELECT COUNT(id) FROM students WHERE exam_id = ?", (exam_id,))
    count = cursor.fetchone()[0]
    db.close()
    return count


def get_average_total_score_for_exam(exam_id: str) -> float:
    """
    计算并返回指定考试的总平均分。

    Args:
        exam_id (str): 考试ID。

    Returns:
        float: 该考试的总平均分。如果没有学生或得分，则返回0.0。
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute(
            "SELECT AVG(total_score) FROM students WHERE exam_id = ?",
            (exam_id,)
        )
        result = cursor.fetchone()
        return result[0] if result and result[0] is not None else 0.0
    except Exception as e:
        logger.error(f"为考试 '{exam_id}' 计算总平均分时出错: {e}", exc_info=True)
        return 0.0
    finally:
        db.close() 


# ==================== Core层其他操作相关 ====================

def create_student_if_not_exists(db: DatabaseManager, exam_id: str, secret_code: str) -> int:
    """
    获取或创建学生记录，并返回学生ID。
    此函数希望在现有数据库事务中运行，因此直接接收一个DatabaseManager实例。
    """
    try:
        cursor = db.conn.cursor()
        cursor.execute("SELECT id FROM students WHERE exam_id = ? AND secret_code = ?", (exam_id, secret_code))
        student_row = cursor.fetchone()
        
        if student_row:
            return student_row[0]
        
        cursor.execute("INSERT INTO students (exam_id, secret_code) VALUES (?, ?)", (exam_id, secret_code))
        
        last_id = cursor.lastrowid
        if last_id is None:
            cursor.execute("SELECT id FROM students WHERE exam_id = ? AND secret_code = ?", (exam_id, secret_code))
            student_row = cursor.fetchone()
            if student_row:
                return student_row[0]
            else:
                raise RuntimeError("Failed to create or find student after insert.")
        return last_id
            
    except Exception as e:
        logger.error(f"创建或获取学生(exam_id={exam_id}, secret_code={secret_code})时失败: {e}", exc_info=True)
        raise

def get_student_total_score(exam_id: str, student_id: int) -> float:
    """获取学生总分。
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
        
    Returns:
        学生总分，如果找不到返回0.0
    """
    db = _get_db()
    result = db.conn.execute(
        "SELECT total_score FROM students WHERE exam_id = ? AND id = ?",
        (exam_id, student_id),
    ).fetchone()
    db.close()
    return result[0] if result and result[0] is not None else 0.0

def update_student_total_score(exam_id: str, student_id: int, total_score: float) -> None:
    """更新学生总分。
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
        total_score: 总分
    """
    db = _get_db()
    with db.conn:
        db.conn.execute(
            "UPDATE students SET total_score = ? WHERE exam_id = ? AND id = ?",
            (total_score, exam_id, student_id),
        )
    db.close()

def calculate_and_update_student_total_score(exam_id: str, student_id: int) -> float:
    """
    计算并更新学生在指定考试中的总分。

    Args:
        exam_id: 考试ID。
        student_id: 学生ID。

    Returns:
        float: 计算出的总分。
    """
    logger.debug(f"计算学生总分: E{exam_id}-S{student_id}")

    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute(
            "SELECT SUM(score) FROM results WHERE exam_id = ? AND student_id = ? AND score IS NOT NULL",
            (exam_id, student_id),
        )
        result = cursor.fetchone()
        total_score = float(result[0]) if result and result[0] is not None else 0.0

        # 更新学生总分
        update_student_total_score(exam_id, student_id, total_score)

        logger.debug(f"学生总分已更新: E{exam_id}-S{student_id}, 总分: {total_score}")
        return total_score
    except Exception as e:
        logger.error(f"计算学生总分时出错: E{exam_id}-S{student_id}, 错误: {e}", exc_info=True)
        return 0.0
    finally:
        db.close()

def batch_update_students_total_score(exam_id: str) -> int:
    """
    批量计算并更新指定考试下所有考生的总分。
    只需一次SQL即可完成所有考生的总分计算与写入。

    Args:
        exam_id: 考试ID。

    Returns:
        int: 受影响的考生数。
    """
    db = _get_db()
    try:
        with db.conn:
            # 用一条SQL批量更新所有考生的总分
            result = db.conn.execute(
                """
                UPDATE students
                SET total_score = (
                    SELECT IFNULL(SUM(score), 0)
                    FROM results
                    WHERE results.exam_id = students.exam_id
                      AND results.student_id = students.id
                      AND results.score IS NOT NULL
                )
                WHERE students.exam_id = ?
                """,
                (exam_id,)
            )
            return result.rowcount if hasattr(result, 'rowcount') else 0
    finally:
        db.close()

# ==================== 内部辅助函数 ====================

def _get_db() -> DatabaseManager:
    return DatabaseManager(DB_PATH) 