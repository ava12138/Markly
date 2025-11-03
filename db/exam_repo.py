"""exam_repo.py
试卷与题目信息的持久化操作。
"""

from __future__ import annotations

from typing import Dict, Optional, TYPE_CHECKING, List, Any
import logging
import json

from schemas import ExamPaper
from .manager import DatabaseManager
from .question_repo import list_questions_by_exam
from . import DB_PATH

logger = logging.getLogger(__name__)

__all__ = [
    "save_exam_paper",
    "list_exam_papers",
    "get_exam_paper",
    "exam_exists",
    "update_question_answer",
    "batch_update_question_answers",
]

if TYPE_CHECKING:
    from schemas import ExamPaper


# ==================== Backend API 客户端相关 ====================

def get_exam_paper(exam_id: str) -> Optional["ExamPaper"]:
    """按 ID 获取单份试卷模板。"""
    db = _get_db()
    # 查询 exam 记录
    exam_row = db.conn.execute(
        "SELECT name, description, total_score, img_root_path FROM exams WHERE exam_id = ?",
        (exam_id,)
    ).fetchone()
    
    if exam_row is None:
        return None
    
    # 查询 questions 记录
    questions_list = list_questions_by_exam(exam_id)
    
    paper = ExamPaper(
        id=exam_id,
        name=exam_row[0],
        description=exam_row[1],
        total_score=exam_row[2],
        img_root_path=exam_row[3],  # 填充 img_root_path
        questions=questions_list,
    )
    
    db.close()
    return paper


def list_exam_papers() -> Dict[str, "ExamPaper"]:
    """列出所有考试/试卷模板。"""
    db = _get_db()
    # 查询所有 exams，包含 img_root_path
    exams_rows = db.conn.execute(
        "SELECT exam_id, name, description, total_score, img_root_path FROM exams;"
    ).fetchall()
    
    papers = {}
    for e_row in exams_rows:
        exam_id = e_row[0]
        papers[exam_id] = ExamPaper(
            id=exam_id,
            name=e_row[1],
            description=e_row[2],
            total_score=e_row[3],
            img_root_path=e_row[4],  # 填充 img_root_path
            questions=list_questions_by_exam(exam_id),
        )
    return papers


def exam_exists(exam_id: str) -> bool:
    """
    检查具有指定ID的试卷是否存在于数据库中。
    
    Args:
        exam_id: 要检查的试卷ID。
        
    Returns:
        如果试卷存在，则返回 True，否则返回 False。
    """
    db = _get_db()
    try:
        cursor = db.conn.execute("SELECT 1 FROM exams WHERE exam_id = ? LIMIT 1", (exam_id,))
        result = cursor.fetchone()
        return result is not None
    except Exception as e:
        logger.error(f"检查试卷 '{exam_id}' 是否存在时出错: {e}", exc_info=True)
        return False
    finally:
        db.close()


# ==================== Scripts 脚本相关 ====================

def save_exam_paper(exam_paper: "ExamPaper", img_root_path: Optional[str] = None) -> None:
    """保存（新增或更新）试卷模板到数据库。
    
    如果 exam_id 已存在，会先删除旧的题目信息，再插入新的，实现覆盖更新。
     exams 表中的信息会通过 INSERT OR IGNORE 更新。
    """
    db = _get_db()
    
    with db.conn:
        db.conn.execute(
            """
            INSERT INTO exams (exam_id, name, description, total_score, img_root_path)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(exam_id) DO UPDATE SET
                name=excluded.name,
                description=excluded.description,
                total_score=excluded.total_score,
                img_root_path=excluded.img_root_path;
            """,
            (
                exam_paper.id,
                exam_paper.name,
                getattr(exam_paper, "description", None),
                exam_paper.total_score,
                img_root_path,
            ),
        )

        db.conn.execute("DELETE FROM questions WHERE exam_id = ?", (exam_paper.id,))
        
        _insert_questions_for_paper(db, exam_paper)

    logger.info(f"试卷 {exam_paper.id} 已成功保存至数据库。")
    db.close()


# ==================== 内部辅助函数 ====================

def _get_db() -> DatabaseManager:
    return DatabaseManager(DB_PATH)


def _insert_questions_for_paper(db: DatabaseManager, exam_paper: "ExamPaper") -> None:
    """内部辅助函数：将 ExamPaper 对象中的题目列表插入数据库。"""
    questions_to_insert = []
    for q in exam_paper.questions:
        questions_to_insert.append((
            exam_paper.id,
            q.id,
            q.content,
            q.standard_answer,
            q.score,
            q.question_type,
            q.num_blanks,
            q.explanation,
            json.dumps(q.crop_coordinates if q.crop_coordinates else {}, ensure_ascii=False)
        ))

    if questions_to_insert:
        db.conn.executemany(
            """
            INSERT INTO questions (exam_id, question_id, content, standard_answer, score, question_type, num_blanks, explanation, crop_coordinates)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            questions_to_insert
        )
        logger.info(f"成功为试卷 '{exam_paper.id}' 插入 {len(questions_to_insert)} 条题目记录。")


def batch_update_question_answers(exam_id: str, answers: List[Dict[str, Any]]) -> int:
    """
    批量更新试卷题目的标准答案和解析
    
    Args:
        exam_id: 试卷ID
        answers: 答案列表，每个包含question_id、answer和可选的explanation字段
        
    Returns:
        成功更新的题目数量
    """
    db = _get_db()
    success_count = 0
    
    try:
        with db.conn:
            for answer_data in answers:
                question_id = answer_data.get("question_id")
                answer = answer_data.get("answer", "")
                explanation = answer_data.get("explanation")
                
                if question_id is None:
                    logger.warning(f"跳过无效的答案数据: {answer_data}")
                    continue
                
                # 构建动态SQL语句
                if explanation is not None:
                    cursor = db.conn.execute(
                        "UPDATE questions SET standard_answer = ?, explanation = ? WHERE exam_id = ? AND question_id = ?",
                        (answer, explanation, exam_id, question_id)
                    )
                    logger.debug(f"成功更新试卷 {exam_id} 题目 {question_id} 的标准答案和解析")
                else:
                    cursor = db.conn.execute(
                        "UPDATE questions SET standard_answer = ? WHERE exam_id = ? AND question_id = ?",
                        (answer, exam_id, question_id)
                    )
                    logger.debug(f"成功更新试卷 {exam_id} 题目 {question_id} 的标准答案")
                
                if cursor.rowcount > 0:
                    success_count += 1
                else:
                    logger.warning(f"题目 {question_id} 在试卷 {exam_id} 中不存在")
        
        logger.info(f"批量更新完成，成功更新 {success_count}/{len(answers)} 个题目")
        return success_count
        
    except Exception as e:
        logger.error(f"批量更新题目答案失败: {e}", exc_info=True)
        raise
    finally:
        db.close()


def update_question_answer(exam_id: str, question_id: int, answer: str, explanation: str = None) -> bool:
    """
    更新指定题目的标准答案和解析
    
    Args:
        exam_id: 试卷ID
        question_id: 题目ID
        answer: 新的标准答案
        explanation: 新的解析内容（可选）
        
    Returns:
        更新成功返回True，题目不存在返回False
    """
    db = _get_db()
    
    try:
        with db.conn:
            # 构建动态SQL语句
            if explanation is not None:
                cursor = db.conn.execute(
                    "UPDATE questions SET standard_answer = ?, explanation = ? WHERE exam_id = ? AND question_id = ?",
                    (answer, explanation, exam_id, question_id)
                )
                logger.info(f"成功更新试卷 {exam_id} 题目 {question_id} 的标准答案和解析")
            else:
                cursor = db.conn.execute(
                    "UPDATE questions SET standard_answer = ? WHERE exam_id = ? AND question_id = ?",
                    (answer, exam_id, question_id)
                )
                logger.info(f"成功更新试卷 {exam_id} 题目 {question_id} 的标准答案")
            
            if cursor.rowcount > 0:
                return True
            else:
                logger.warning(f"题目 {question_id} 在试卷 {exam_id} 中不存在")
                return False
                
    except Exception as e:
        logger.error(f"更新题目答案失败: {e}", exc_info=True)
        raise
    finally:
        db.close()
