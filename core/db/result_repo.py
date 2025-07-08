"""result_repo.py
OCR 与阅卷结果相关操作。
"""
from __future__ import annotations
import logging
from typing import List, Optional

from .manager import DatabaseManager
from . import DB_PATH
from .student_repo import update_student_total_score
from schemas import GradeResult, OcrResult

__all__ = [
    "upsert_ocr_result",
    "upsert_grade_result",
    "calculate_and_update_student_total_score",
    "get_average_score_for_question",
    "get_ocr_results_for_student",
    "get_grade_result",
    "get_result",
    "get_results_with_user_info",
]

logger = logging.getLogger(__name__)


# ==================== Backend API 客户端相关 ====================

def get_grade_result(exam_id: str, student_id: int, question_id: int) -> Optional[GradeResult]:
    """获取单个题目的阅卷结果。"""
    logger.debug(f"开始获取阅卷结果: E{exam_id}-S{student_id}-Q{question_id}")
    sql = "SELECT score, grader_comment FROM results WHERE exam_id = ? AND student_id = ? AND question_id = ?;"
    db = _get_db()
    row = db.conn.execute(sql, (exam_id, student_id, question_id)).fetchone()
    db.close()
    if row and row[0] is not None:
        logger.info(f"成功获取到阅卷结果: E{exam_id}-S{student_id}-Q{question_id}")
        return GradeResult(
            exam_id=exam_id,
            student_id=student_id,
            question_id=question_id,
            score=row[0],
            grader_comment=row[1]
        )
    logger.debug(f"未找到或无有效分数的阅卷结果: E{exam_id}-S{student_id}-Q{question_id}")
    return None


def get_ocr_results_for_student(exam_id: str, student_id: int) -> List[OcrResult]:
    """
    获取指定学生在某场考试中的所有OCR识别结果。
    
    Args:
        exam_id: 考试ID。
        student_id: 学生ID。
        
    Returns:
        包含OcrResult对象的列表。
    """
    logger.debug(f"开始获取学生OCR结果: E{exam_id}-S{student_id}")
    sql = "SELECT question_id, recognized_text FROM results WHERE exam_id = ? AND student_id = ? AND recognized_text IS NOT NULL;"
    db = _get_db()
    rows = db.conn.execute(sql, (exam_id, student_id)).fetchall()
    db.close()
    
    results = []
    for row in rows:
        results.append(OcrResult(
            exam_id=exam_id,
            student_id=student_id,
            question_id=row[0],
            recognized_text=row[1]
        ))
    
    logger.debug(f"成功获取到 {len(results)} 条OCR结果")
    return results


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
            (exam_id, question_id)
        )
        result = cursor.fetchone()
        return result[0] if result and result[0] is not None else 0.0
    except Exception as e:
        logger.error(f"为考试 '{exam_id}' 题目 {question_id} 计算平均分时出错: {e}", exc_info=True)
        return 0.0
    finally:
        db.close()


# ==================== Core层其他操作相关 ====================

def upsert_ocr_result(result: OcrResult, user_id: int = None) -> None:
    """
    插入或更新单条OCR识别结果。
    
    Args:
        result: OcrResult 数据模型对象，包含了所有必要信息。
        user_id: 操作用户ID，用于记录历史
    """
    logger.debug(f"开始写入OCR结果: E{result.exam_id}-S{result.student_id}-Q{result.question_id}")
    
    # 获取旧值用于历史记录
    old_text = None
    if user_id:
        try:
            old_result = get_result(result.exam_id, result.student_id, result.question_id)
            old_text = old_result.get("recognized_text") if old_result else None
        except:
            pass
    
    sql = """
    INSERT INTO results (exam_id, student_id, question_id, recognized_text, updated_by, updated_at)
    VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
    ON CONFLICT(exam_id, student_id, question_id) 
    DO UPDATE SET 
        recognized_text = excluded.recognized_text,
        updated_by = excluded.updated_by,
        updated_at = CURRENT_TIMESTAMP;
    """
    db = _get_db()
    try:
        with db.conn:
            db.conn.execute(
                sql, (result.exam_id, result.student_id, result.question_id, result.recognized_text, user_id)
            )
        
        # 记录历史（如果有用户ID且内容发生变化）
        if user_id and old_text != result.recognized_text:
            from .grading_history_repo import record_grading_operation
            record_grading_operation(
                exam_id=result.exam_id,
                student_id=result.student_id,
                question_id=result.question_id,
                user_id=user_id,
                operation_type="ocr_edit",
                old_value=old_text,
                new_value=result.recognized_text
            )
        
        logger.info(f"成功写入OCR结果: E{result.exam_id}-S{result.student_id}-Q{result.question_id}")
    except Exception as e:
        logger.error(f"写入OCR结果失败: E{result.exam_id}-S{result.student_id}-Q{result.question_id}, 错误: {e}", exc_info=True)
        raise
    finally:
        db.close()


def upsert_grade_result(result: GradeResult, user_id: int = None) -> None:
    """
    插入或更新单条阅卷结果。
    
    Args:
        result: GradeResult 数据模型对象，包含了所有必要信息。
        user_id: 操作用户ID，用于记录历史
    """
    logger.debug(f"开始写入阅卷结果: E{result.exam_id}-S{result.student_id}-Q{result.question_id}, 分数: {result.score}")
    
    # 获取旧值用于历史记录
    old_score = None
    old_comment = None
    if user_id:
        try:
            old_result = get_result(result.exam_id, result.student_id, result.question_id)
            if old_result:
                old_score = old_result.get("score")
                old_comment = old_result.get("grader_comment")
        except:
            pass
    
    sql = """
    INSERT INTO results (exam_id, student_id, question_id, score, grader_comment, updated_by, updated_at)
    VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
    ON CONFLICT(exam_id, student_id, question_id) 
    DO UPDATE SET 
        score = excluded.score, 
        grader_comment = excluded.grader_comment,
        updated_by = excluded.updated_by,
        updated_at = CURRENT_TIMESTAMP;
    """
    db = _get_db()
    try:
        with db.conn:
            db.conn.execute(
                sql,
                (
                    result.exam_id,
                    result.student_id,
                    result.question_id,
                    result.score,
                    result.grader_comment,
                    user_id,
                ),
            )
        
        # 记录历史（只有人为操作才记录，AI批量阅卷不记录）
        if user_id and (old_score != result.score or old_comment != result.grader_comment):
            from .grading_history_repo import record_grading_operation
            # 根据变化类型记录不同的操作类型
            if old_score != result.score:
                operation_type = "score_edit"  # 编辑分数
                record_grading_operation(
                    exam_id=result.exam_id,
                    student_id=result.student_id,
                    question_id=result.question_id,
                    user_id=user_id,
                    operation_type=operation_type,
                    old_score=old_score,
                    new_score=result.score,
                    old_value=old_comment,
                    new_value=result.grader_comment
                )
            elif old_comment != result.grader_comment:
                operation_type = "manual_grade"  # 修正grade
                record_grading_operation(
                    exam_id=result.exam_id,
                    student_id=result.student_id,
                    question_id=result.question_id,
                    user_id=user_id,
                    operation_type=operation_type,
                    old_score=old_score,
                    new_score=result.score,
                    old_value=old_comment,
                    new_value=result.grader_comment
                )
        
        logger.info(f"成功写入阅卷结果: E{result.exam_id}-S{result.student_id}-Q{result.question_id}")
    except Exception as e:
        logger.error(f"写入阅卷结果失败: E{result.exam_id}-S{result.student_id}-Q{result.question_id}, 错误: {e}", exc_info=True)
        raise
    finally:
        db.close()


def calculate_and_update_student_total_score(exam_id: str, student_id: int) -> float:
    """
    计算并更新学生的总分。
    
    该函数会查询数据库中该学生在指定考试中所有题目的得分，
    计算总分，并更新 students 表中的 total_score 字段。
    
    Args:
        exam_id: 考试ID。
        student_id: 学生ID。
        
    Returns:
        计算出的总分。
    """
    logger.debug(f"开始计算学生总分: E{exam_id}-S{student_id}")
    
    db = _get_db()
    try:
        # 计算该学生在该考试中所有题目的得分总和
        cursor = db.conn.cursor()
        cursor.execute(
            "SELECT SUM(score) FROM results WHERE exam_id = ? AND student_id = ? AND score IS NOT NULL",
            (exam_id, student_id)
        )
        result = cursor.fetchone()
        total_score = result[0] if result and result[0] is not None else 0.0
        
        # 更新 students 表中的总分
        update_student_total_score(exam_id, student_id, total_score)
        
        logger.info(f"成功更新学生总分: E{exam_id}-S{student_id}, 总分: {total_score}")
        return total_score
        
    except Exception as e:
        logger.error(f"计算和更新学生总分失败: E{exam_id}-S{student_id}, 错误: {e}", exc_info=True)
        return 0.0
    finally:
        db.close()


# ==================== 内部辅助函数 ====================

def _get_db() -> DatabaseManager:
    return DatabaseManager(DB_PATH) 