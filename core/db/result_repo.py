"""result_repo.py
OCR 与阅卷结果相关操作。
"""
from __future__ import annotations
import logging
from typing import List, Dict, Optional

from .manager import DatabaseManager
from . import DB_PATH
from .student_repo import update_student_total_score
from core.schemas import GradeResult, OcrResult

__all__ = [
    "upsert_ocr_result",
    "upsert_grade_result",
    "calculate_and_update_student_total_score",
    "get_average_score_for_question",
    "get_ocr_results_for_student",
    "get_grade_result",
]

logger = logging.getLogger(__name__)

def _get_db() -> DatabaseManager:
    return DatabaseManager(DB_PATH)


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


def upsert_ocr_result(result: OcrResult) -> None:
    """
    插入或更新单条OCR识别结果。
    
    Args:
        result: OcrResult 数据模型对象，包含了所有必要信息。
    """
    logger.debug(f"开始写入OCR结果: E{result.exam_id}-S{result.student_id}-Q{result.question_id}")
    sql = """
    INSERT INTO results (exam_id, student_id, question_id, recognized_text)
    VALUES (?, ?, ?, ?)
    ON CONFLICT(exam_id, student_id, question_id) 
    DO UPDATE SET recognized_text = excluded.recognized_text;
    """
    db = _get_db()
    try:
        with db.conn:
            db.conn.execute(
                sql, (result.exam_id, result.student_id, result.question_id, result.recognized_text)
            )
        logger.info(f"成功写入OCR结果: E{result.exam_id}-S{result.student_id}-Q{result.question_id}")
    except Exception as e:
        logger.error(f"写入OCR结果失败: E{result.exam_id}-S{result.student_id}-Q{result.question_id}, 错误: {e}", exc_info=True)
        raise
    finally:
        db.close()


def upsert_grade_result(result: GradeResult) -> None:
    """
    插入或更新单条阅卷结果。
    
    Args:
        result: GradeResult 数据模型对象，包含了所有必要信息。
    """
    logger.debug(f"开始写入阅卷结果: E{result.exam_id}-S{result.student_id}-Q{result.question_id}, 分数: {result.score}")
    sql = """
    INSERT INTO results (exam_id, student_id, question_id, score, grader_comment)
    VALUES (?, ?, ?, ?, ?)
    ON CONFLICT(exam_id, student_id, question_id) 
    DO UPDATE SET score = excluded.score, grader_comment = excluded.grader_comment;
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
                ),
            )
        logger.info(f"成功写入阅卷结果: E{result.exam_id}-S{result.student_id}-Q{result.question_id}")
    except Exception as e:
        logger.error(f"写入阅卷结果失败: E{result.exam_id}-S{result.student_id}-Q{result.question_id}, 错误: {e}", exc_info=True)
        raise
    finally:
        db.close()


def get_ocr_results_for_student(exam_id: str, student_id: int) -> List[OcrResult]:
    """
    获取指定学生在某场考试中的所有OCR识别结果。
    
    Args:
        exam_id: 考试ID。
        student_id: 学生ID。
        
    Returns:
        一个包含 OcrResult 对象的列表。
    """
    logger.debug(f"开始获取学生OCR识别结果: E{exam_id}-S{student_id}")
    sql = "SELECT question_id, recognized_text FROM results WHERE exam_id = ? AND student_id = ? AND recognized_text IS NOT NULL;"
    db = _get_db()
    rows = db.conn.execute(sql, (exam_id, student_id)).fetchall()
    db.close()
    
    results = [
        OcrResult(
            exam_id=exam_id,
            student_id=student_id,
            question_id=row[0],
            recognized_text=row[1]
        ) for row in rows
    ]
    logger.debug(f"成功获取学生全部OCR结果: E{exam_id}-S{student_id}, 共{len(results)}条")
    return results


def get_average_score_for_question(exam_id: str, question_id: int) -> float:
    """
    计算并返回指定考试中单个问题的平均分。

    Args:
        exam_id (str): 考试ID。
        question_id (int): 问题ID。

    Returns:
        float: 该问题的平均分。如果没有有效得分记录，则返回0.0。
    """
    logger.debug(f"开始计算题目平均分: E{exam_id}-Q{question_id}")
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute(
            "SELECT AVG(score) FROM results WHERE exam_id = ? AND question_id = ? AND score IS NOT NULL",
            (exam_id, question_id)
        )
        result = cursor.fetchone()
        avg_score = result[0] if result and result[0] is not None else 0.0
        logger.info(f"成功计算题目平均分: E{exam_id}-Q{question_id}, 平均分: {avg_score:.2f}")
        return avg_score
    except Exception as e:
        logger.error(f"为问题 '{question_id}' 计算平均分时出错: {e}", exc_info=True)
        return 0.0
    finally:
        db.close()


def calculate_and_update_student_total_score(exam_id: str, student_id: int) -> float:
    """
    计算并更新单个学生的总分。
    该函数首先从 results 表中加总指定学生在某场考试中的所有题目得分，
    然后调用 student_repo 中的函数来更新 students 表中的总分记录。

    Args:
        exam_id (str): 考试ID。
        student_id (int): 学生ID。

    Returns:
        float: 计算出的总分。如果该学生没有任何得分记录，则返回0.0。
    """
    logger.debug(f"开始计算并更新学生总分: E{exam_id}-S{student_id}")
    db = _get_db()
    cursor = db.conn.cursor()

    try:
        # 1. 从 results 表计算总分
        cursor.execute(
            "SELECT SUM(score) FROM results WHERE exam_id = ? AND student_id = ?",
            (exam_id, student_id)
        )
        result = cursor.fetchone()
        total_score = result[0] if result and result[0] is not None else 0.0
        logger.debug(f"计算得到学生总分: E{exam_id}-S{student_id}, 总分: {total_score}")

        # 2. 更新 students 表中的总分
        # 注意：这里我们直接调用了另一个 repo 的函数，
        # 这是一个需要谨慎处理的跨模块依赖。
        # 但在业务逻辑上，计算总分和更新总分是紧密耦合的。
        update_student_total_score(exam_id, student_id, total_score)
        
        logger.info(f"成功更新学生总分: E{exam_id}-S{student_id}")
        return total_score

    except Exception as e:
        logger.error(f"为学生ID {student_id} 计算总分时出错: {e}", exc_info=True)
        # 发生错误时也应确保返回一个值
        return 0.0
    finally:
        db.close() 