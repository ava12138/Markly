"""image_repo.py
图片路径相关操作。
"""
from __future__ import annotations
import logging
import re
from pathlib import Path
from typing import List, Dict, Optional

from .manager import DatabaseManager
from . import DB_PATH
from .student_repo import create_student_if_not_exists

logger = logging.getLogger(__name__)

__all__ = [
    "list_images_by_exam",
    "list_images_by_student",
    "get_student_question_image",
    "insert_image_record",
]


# ==================== Backend API 客户端相关 ====================

def list_images_by_exam(exam_id: str) -> List[Dict]:
    """
    根据考试ID列出所有相关的图片记录。
    
    Args:
        exam_id: 考试ID。
        
    Returns:
        一个包含图片信息的字典列表。
    """
    db = _get_db()
    query = """
        SELECT i.id, i.exam_id, i.student_id, i.img_type, i.level1_dir, i.level2_dir, i.question_id, i.img_path, s.secret_code
        FROM images i
        JOIN students s ON i.student_id = s.id
        WHERE i.exam_id = ?
        ORDER BY s.id, i.question_id
    """
    try:
        cursor = db.conn.cursor()
        cursor.execute(query, (exam_id,))
        rows = cursor.fetchall()
        
        # 将元组结果转换为字典列表
        columns = [description[0] for description in cursor.description]
        results = [dict(zip(columns, row)) for row in rows]
        
        return results if results else []
    except Exception as e:
        logger.error(f"根据考试ID '{exam_id}' 查询图片时出错: {e}", exc_info=True)
        return []
    finally:
        db.close()


def list_images_by_student(exam_id: str, student_id: int) -> List[Dict]:
    """列出学生所有图片记录"""
    db = _get_db()
    query = """
        SELECT i.id, i.exam_id, i.student_id, i.img_type, i.level1_dir, i.level2_dir, i.question_id, i.img_path, s.secret_code
        FROM images i
        JOIN students s ON i.student_id = s.id
        WHERE i.exam_id = ? AND i.student_id = ?
        ORDER BY i.question_id, i.img_type
    """
    cursor = db.conn.cursor()
    cursor.execute(query, (exam_id, student_id))
    rows = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]
    db.close()
    return [dict(zip(columns, row)) for row in rows]


def get_student_question_image(exam_id: str, secret_code: str, question_id: int) -> str | None:
    """根据考试ID、学生密号和题号获取图片路径
    
    Args:
        exam_id: 考试ID
        secret_code: 学生密号
        question_id: 题号
        
    Returns:
        图片的完整路径，如果未找到返回None
    """
    db = _get_db()
    
    # 首先获取学生ID
    student_row = db.conn.execute(
        "SELECT id FROM students WHERE exam_id = ? AND secret_code = ?",
        (exam_id, secret_code)
    ).fetchone()
    
    if not student_row:
        db.close()
        return None
    
    student_id = student_row[0]
    
    # 获取该学生该题的图片路径
    image_row = db.conn.execute(
        "SELECT img_path FROM images WHERE exam_id = ? AND student_id = ? AND question_id = ?",
        (exam_id, student_id, question_id)
    ).fetchone()
    
    db.close()
    
    if image_row:
        return image_row[0]
    return None


def insert_image_record(
    exam_id: str,
    student_id: int,
    img_type: str,
    level1_dir: str,
    level2_dir: str,
    img_path: Path,
    scan_root_path: Path,
    question_id: Optional[int] = None,
):
    """将单条图片记录插入数据库"""
    relative_path = img_path.relative_to(scan_root_path)
    _insert_image_record(
        db=_get_db(),
        exam_id=exam_id,
        student_id=student_id,
        img_type=img_type,
        level1_dir=level1_dir,
        level2_dir=level2_dir,
        img_path=str(relative_path),
        question_id=question_id,
    )


# ==================== 内部辅助函数 ====================

def _get_db() -> DatabaseManager:
    return DatabaseManager(DB_PATH)


def _insert_image_record(
    db: DatabaseManager,
    exam_id: str,
    student_id: int,
    img_type: str,
    level1_dir: str,
    level2_dir: str,
    img_path: str,
    question_id: Optional[int] = None,
):
    """
    内部辅助函数：将单条图片记录插入数据库。
    使用 INSERT OR IGNORE 避免重复插入。
    """
    db.conn.execute(
        """
        INSERT OR IGNORE INTO images (exam_id, student_id, img_type, level1_dir, level2_dir, question_id, img_path)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            exam_id,
            student_id,
            img_type,
            level1_dir,
            level2_dir,
            question_id,
            img_path,
        ),
    ) 