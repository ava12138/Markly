"""result_repo.py
OCR 与阅卷结果相关操作。
"""
from __future__ import annotations
import logging
from typing import List, Optional, Dict, Any

from .manager import DatabaseManager
from . import DB_PATH
from schemas import GradeResult, OcrResult

__all__ = [
    "upsert_ocr_result",
    "upsert_grade_result",
    "get_average_score_for_question",
    "get_result",
    "get_results_by_student",
    "get_results_by_question",
    "get_ungraded_results",
    "get_results_with_user_info",
    "get_student_completion_status",
    "get_manual_score_for_student_question",

]

logger = logging.getLogger(__name__)


# ==================== Backend API 客户端相关 ====================

def get_result(exam_id: str, student_id: int, question_id: int) -> Optional[dict]:
    """
    获取单条结果记录的完整信息。
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
        question_id: 题目ID
        
    Returns:
        包含完整结果信息的字典，如果不存在返回None
    """
    logger.debug(f"获取结果记录: E{exam_id}-S{student_id}-Q{question_id}")
    
    sql = """
    SELECT recognized_text, score, grader_comment, created_by, updated_by, created_at, updated_at
    FROM results 
    WHERE exam_id = ? AND student_id = ? AND question_id = ?
    """
    
    db = _get_db()
    try:
        row = db.conn.execute(sql, (exam_id, student_id, question_id)).fetchone()
        if row:
            return {
                "exam_id": exam_id,
                "student_id": student_id,
                "question_id": question_id,
                "recognized_text": row[0],
                "score": row[1],
                "grader_comment": row[2],
                "created_by": row[3],
                "updated_by": row[4],
                "created_at": row[5],
                "updated_at": row[6]
            }
        return None
    except Exception as e:
        logger.error(f"获取结果记录失败: E{exam_id}-S{student_id}-Q{question_id}, 错误: {e}", exc_info=True)
        return None
    finally:
        db.close()

def get_results_by_student(exam_id: str, student_id: int) -> Optional[list]:
    """
    获取学生所有题目结果的完整信息列表。
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
        
    Returns:
        包含完整结果信息的字典列表，如果不存在返回None
    """
    logger.debug(f"获取结果记录: E{exam_id}-S{student_id}")
    sql = """
    SELECT question_id, recognized_text, score, grader_comment, created_by, updated_by, created_at, updated_at
    FROM results 
    WHERE exam_id = ? AND student_id = ?
    """
    db = _get_db()
    try:
        rows = db.conn.execute(sql, (exam_id, student_id)).fetchall()
        if rows:
            return [
                {
                    "question_id": row[0],
                    "recognized_text": row[1],
                    "score": row[2],
                    "grader_comment": row[3],
                    "created_by": row[4],
                    "updated_by": row[5],
                    "created_at": row[6],
                    "updated_at": row[7]
                }
                for row in rows
            ]
        return None
    except Exception as e:
        logger.error(f"获取结果记录失败: E{exam_id}-S{student_id}, 错误: {e}", exc_info=True)
        return None
    finally:
        db.close()

def get_results_by_question(exam_id: str, question_id: int, page: int = 1, page_size: int = 50) -> (Optional[list], int):
    """
    分页获取单个题目的所有学生作答结果。
    
    Args:
        exam_id: 考试ID
        question_id: 题目ID
        page: 页码 (从1开始)
        page_size: 每页数量
        
    Returns:
        一个元组，包含 (结果列表, 总记录数)
    """
    logger.debug(f"分页获取题目结果: E{exam_id}-Q{question_id}, Page{page}, Size{page_size}")
    
    offset = (page - 1) * page_size
    
    db = _get_db()
    try:
        # 首先获取总记录数 (增加JOIN确保数据一致性)
        count_sql = """
        SELECT COUNT(r.id) 
        FROM results r
        JOIN students s ON r.student_id = s.id AND r.exam_id = s.exam_id
        WHERE r.exam_id = ? AND r.question_id = ?
        """
        total_records = db.conn.execute(count_sql, (exam_id, question_id)).fetchone()[0]
        
        if total_records == 0:
            return None, 0

        # 然后获取分页数据 (增加JOIN确保数据一致性)
        sql = """
        SELECT r.student_id, s.secret_code, r.recognized_text, r.score, r.grader_comment
        FROM results r
        JOIN students s ON r.student_id = s.id AND r.exam_id = s.exam_id
        WHERE r.exam_id = ? AND r.question_id = ?
        ORDER BY s.id
        LIMIT ? OFFSET ?
        """
        rows = db.conn.execute(sql, (exam_id, question_id, page_size, offset)).fetchall()
        
        if rows:
            results = [
                {
                    "student_id": row[0],
                    "secret_code": row[1],
                    "recognized_text": row[2],
                    "score": row[3],
                    "grader_comment": row[4],
                }
                for row in rows
            ]
            return results, total_records
        return None, total_records

    except Exception as e:
        logger.error(f"分页获取题目结果失败: E{exam_id}-Q{question_id}, 错误: {e}", exc_info=True)
        return None, 0
    finally:
        db.close()


def get_results_with_user_info(exam_id: str, student_id: int = None) -> List[dict]:
    """
    获取结果记录，包含用户信息。
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID（可选）
        
    Returns:
        包含结果和用户信息的字典列表
    """
    logger.debug(f"获取带用户信息的结果: E{exam_id}, S{student_id}")
    
    base_sql = """
    SELECT r.exam_id, r.student_id, r.question_id, r.recognized_text, r.score, r.grader_comment,
           r.created_at, r.updated_at,
           creator.username as created_by_username, creator.full_name as created_by_name,
           updater.username as updated_by_username, updater.full_name as updated_by_name
    FROM results r
    LEFT JOIN users creator ON r.created_by = creator.id
    LEFT JOIN users updater ON r.updated_by = updater.id
    WHERE r.exam_id = ?
    """
    
    params = [exam_id]
    if student_id is not None:
        base_sql += " AND r.student_id = ?"
        params.append(student_id)
    
    base_sql += " ORDER BY r.student_id, r.question_id"
    
    db = _get_db()
    try:
        rows = db.conn.execute(base_sql, params).fetchall()
        
        results = []
        for row in rows:
            results.append({
                "exam_id": row[0],
                "student_id": row[1],
                "question_id": row[2],
                "recognized_text": row[3],
                "score": row[4],
                "grader_comment": row[5],
                "created_at": row[6],
                "updated_at": row[7],
                "created_by_username": row[8],
                "created_by_name": row[9],
                "updated_by_username": row[10],
                "updated_by_name": row[11]
            })
        
        logger.debug(f"获取到 {len(results)} 条带用户信息的结果")
        return results
    
    except Exception as e:
        logger.error(f"获取带用户信息的结果失败: E{exam_id}, 错误: {e}", exc_info=True)
        return []
    finally:
        db.close()


# ==================== Core层其他操作相关 ====================

def get_average_score_for_question(exam_id: str, question_id: int) -> float:
    """
    计算并返回指定考试中某道题的平均分。

    Args:
        exam_id (str): 考试ID。
        question_id (int): 题目ID。

    Returns:
        float: 该题的平均分。如果没有有效分数，则返回0.0。
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute(
            "SELECT AVG(score) FROM results WHERE exam_id = ? AND question_id = ? AND score IS NOT NULL",
            (exam_id, question_id),
        )
        result = cursor.fetchone()
        if result and result[0] is not None:
            return float(result[0])
        else:
            return 0.0
    except Exception as e:
        logger.error(f"计算题目 '{question_id}' 在考试 '{exam_id}' 中的平均分时出错: {e}", exc_info=True)
        return 0.0
    finally:
        db.close()


def upsert_ocr_result(result: OcrResult, user_id: int = None) -> None:
    """
    更新或插入OCR识别结果。

    Args:
        result: 包含OCR识别结果的 OcrResult 对象。
        user_id: 操作用户ID（可选）。
    """
    logger.debug(f"保存OCR结果: E{result.exam_id}-S{result.student_id}-Q{result.question_id}")

    db = _get_db()
    with db.conn:
        # 检查是否已有记录
        existing = db.conn.execute(
            "SELECT id FROM results WHERE exam_id = ? AND student_id = ? AND question_id = ?",
            (result.exam_id, result.student_id, result.question_id)
        ).fetchone()

        if existing:
            # 更新现有记录
            db.conn.execute(
                """UPDATE results 
                   SET recognized_text = ?, updated_by = ?, updated_at = datetime('now', '+8 hours') 
                   WHERE exam_id = ? AND student_id = ? AND question_id = ?""",
                (result.recognized_text, user_id, result.exam_id, result.student_id, result.question_id)
            )
            logger.debug(f"已更新OCR结果: E{result.exam_id}-S{result.student_id}-Q{result.question_id}")
        else:
            # 插入新记录
            db.conn.execute(
                """INSERT INTO results (exam_id, student_id, question_id, recognized_text, created_by, updated_by, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, datetime('now', '+8 hours'), datetime('now', '+8 hours'))""",
                (result.exam_id, result.student_id, result.question_id, result.recognized_text, user_id, user_id)
            )
            logger.debug(f"已插入新OCR结果: E{result.exam_id}-S{result.student_id}-Q{result.question_id}")

    db.close()


def upsert_grade_result(result: GradeResult, user_id: int = None) -> None:
    """
    更新或插入评分结果。

    Args:
        result: 包含评分结果的 GradeResult 对象。
        user_id: 操作用户ID（可选）。
    """
    logger.debug(f"保存评分结果: E{result.exam_id}-S{result.student_id}-Q{result.question_id}, 分数: {result.score}")

    db = _get_db()
    with db.conn:
        # 检查是否已有记录
        existing = db.conn.execute(
            "SELECT id FROM results WHERE exam_id = ? AND student_id = ? AND question_id = ?",
            (result.exam_id, result.student_id, result.question_id)
        ).fetchone()

        if existing:
            # 更新现有记录
            db.conn.execute(
                """UPDATE results 
                   SET score = ?, grader_comment = ?, updated_by = ?, updated_at = datetime('now', '+8 hours') 
                   WHERE exam_id = ? AND student_id = ? AND question_id = ?""",
                (result.score, result.grader_comment, user_id, result.exam_id, result.student_id, result.question_id)
            )
            logger.debug(f"已更新评分结果: E{result.exam_id}-S{result.student_id}-Q{result.question_id}")
        else:
            # 插入新记录
            db.conn.execute(
                """INSERT INTO results (exam_id, student_id, question_id, score, grader_comment, created_by, updated_by, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now', '+8 hours'), datetime('now', '+8 hours'))""",
                (result.exam_id, result.student_id, result.question_id, result.score, result.grader_comment, user_id, user_id)
            )
            logger.debug(f"已插入新评分结果: E{result.exam_id}-S{result.student_id}-Q{result.question_id}")

    db.close()


def get_student_completion_status(exam_id: str, student_id: int) -> dict:
    """
    获取单个学生的完成状态统计。
    
    Args:
        exam_id: 试卷ID
        student_id: 学生ID
        
    Returns:
        学生完成状态字典
    """
    logger.debug(f"获取学生 S{student_id} 在试卷 E{exam_id} 的完成状态")
    
    db = _get_db()
    try:
        # 总题目数
        total_questions = db.conn.execute(
            "SELECT COUNT(*) FROM questions WHERE exam_id = ?",
            (exam_id,)
        ).fetchone()[0]
        
        # OCR完成数
        ocr_completed = db.conn.execute(
            """SELECT COUNT(*) FROM results 
            WHERE exam_id = ? AND student_id = ? 
            AND recognized_text IS NOT NULL AND recognized_text != ''""",
            (exam_id, student_id)
        ).fetchone()[0]
        
        # 评分完成数
        grading_completed = db.conn.execute(
            """SELECT COUNT(*) FROM results 
            WHERE exam_id = ? AND student_id = ? AND score IS NOT NULL""",
            (exam_id, student_id)
        ).fetchone()[0]
        
        return {
            "student_id": student_id,
            "total_questions": total_questions,
            "ocr_completed": ocr_completed,
            "grading_completed": grading_completed,
            "ocr_rate": (ocr_completed / total_questions * 100) if total_questions > 0 else 0,
            "grading_rate": (grading_completed / total_questions * 100) if total_questions > 0 else 0
        }
        
    except Exception as e:
        logger.error(f"获取学生完成状态失败: {e}", exc_info=True)
        return {
            "student_id": student_id,
            "total_questions": 0,
            "ocr_completed": 0,
            "grading_completed": 0,
            "ocr_rate": 0,
            "grading_rate": 0
        }
    finally:
        db.close()

def get_ungraded_results(exam_id: str) -> List[dict]:
    """
    查询指定考试下，results表中未评分（score和grader_comment均为空或NULL）的题目。
    
    Args:
        exam_id: 考试ID。
    
    Returns:
        字典列表，每个字典包含 student_id, question_id, question_type, recognized_text。
    """
    logger.debug(f"查询未评分结果: exam_id={exam_id}")
    db = _get_db()
    try:
        query = """
            SELECT 
                r.student_id,
                r.question_id,
                q.question_type,
                r.recognized_text
            FROM results r
            JOIN questions q ON r.exam_id = q.exam_id AND r.question_id = q.question_id
            WHERE r.exam_id = ?
              AND (r.score IS NULL)
              AND (r.grader_comment IS NULL OR r.grader_comment = '')
            ORDER BY r.student_id, r.question_id
        """
        cursor = db.conn.cursor()
        cursor.execute(query, (exam_id,))
        rows = cursor.fetchall()
        results = []
        for row in rows:
            results.append({
                "student_id": row[0],
                "question_id": row[1],
                "question_type": row[2],
                "recognized_text": row[3],
            })
        logger.debug(f"查询到 {len(results)} 条未评分记录")
        return results
    except Exception as e:
        logger.error(f"查询未评分结果时出错: {e}", exc_info=True)
        return []
    finally:
        db.close()

def get_manual_score_for_student_question(exam_id: str, secret_code: str, question_id: int) -> Optional[float]:
    """
    获取指定学生指定题目的人工分数
    
    Args:
        exam_id: 考试ID
        secret_code: 学生密号
        question_id: 题目ID
        
    Returns:
        人工分数，如果没有则返回None
    """
    logger.debug(f"获取学生题目人工分数: E{exam_id}-S{secret_code}-Q{question_id}")
    
    sql = '''
    SELECT SUM(ms.score) 
    FROM manual_scores ms
    WHERE ms.exam_id = ? 
      AND ms.secret_code = ? 
      AND ms.score_type = 'single'
      AND ms.question_id LIKE ? || '%'
    '''
    
    db = _get_db()
    try:
        result = db.conn.execute(sql, (exam_id, secret_code, str(question_id))).fetchone()
        score = result[0] if result and result[0] is not None else None
        logger.debug(f"学生题目人工分数查询结果: {score}")
        return score
    except Exception as e:
        logger.error(f"获取学生题目人工分数失败: E{exam_id}-S{secret_code}-Q{question_id}, 错误: {e}", exc_info=True)
        return None
    finally:
        db.close()


# ==================== 内部辅助函数 ====================

def _get_db() -> DatabaseManager:
    return DatabaseManager(DB_PATH) 