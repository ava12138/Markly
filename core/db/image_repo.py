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
    "scan_and_insert_images",
    "list_images_by_exam",
    "list_images_for_question_by_student",
    "list_images_by_student",
    "get_student_question_image",
    "insert_image_record",
]

def _get_db() -> DatabaseManager:
    return DatabaseManager(DB_PATH)


# --- 移植自 manager.py 的内部辅助函数 ---

def _insert_image_record(
    db: DatabaseManager,
    exam_id: str,
    student_id: int,
    img_type: str,
    level1_dir: str,
    level2_dir: str,
    img_path: Path,
    scan_root_path: Path,
    question_id: Optional[int] = None,
):
    """向数据库中插入单条图片记录。"""
    relative_path_str = str(img_path.relative_to(scan_root_path))
    db.conn.execute(
        """
        INSERT OR IGNORE INTO images 
        (exam_id, student_id, img_type, level1_dir, level2_dir, question_id, img_path)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (exam_id, student_id, img_type, level1_dir, level2_dir, question_id, relative_path_str)
    )

# --- 重构后的公开函数 ---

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
    rows = db.conn.execute(
        """
        SELECT img_type, level1_dir, level2_dir, question_id, img_path 
        FROM images 
        WHERE exam_id = ? AND student_id = ? 
        ORDER BY question_id, img_type
        """,
        (exam_id, student_id),
    ).fetchall()
    db.close()
    return [
        {
            "img_type": r[0],
            "level1_dir": r[1], 
            "level2_dir": r[2], 
            "question_id": r[3], 
            "img_path": r[4]
        } for r in rows
    ]


def scan_and_insert_images(exam_id: str, dataset_root: Path | str) -> None:
    """
    扫描目录结构，解析学生和题目信息，并将图片路径写入数据库。
    """
    dataset_root = Path(dataset_root)
    db = _get_db()
    
    # 使用正则表达式从文件名中提取信息
    # 支持两种格式：密号_数字.jpg 和 密号_字母.jpg
    pattern_numeric = re.compile(r"([A-Za-z0-9]+)_(\d+)\.(jpg|png|jpeg)", re.IGNORECASE)
    pattern_letter = re.compile(r"([A-Za-z0-9]+)_([a-c])\.(jpg|png|jpeg)", re.IGNORECASE)
    pattern_backup = re.compile(r"([A-Za-z0-9]+)_b\.(jpg|png|jpeg)", re.IGNORECASE)

    try:
        with db.conn: 
            image_paths = sorted(list(dataset_root.rglob("*.[jp][pn]g")))
            logger.info(f"在 {dataset_root} 中找到 {len(image_paths)} 张图片，开始处理...")

            for img_path in image_paths:
                secret_code = None
                question_id = None
                img_type = None
                
                # 尝试匹配数字格式（密号_数字.jpg）
                match_numeric = pattern_numeric.match(img_path.name)
                if match_numeric:
                    secret_code, question_id_str, _ = match_numeric.groups()
                    question_id = int(question_id_str)
                    img_type = "info" if question_id == 0 else "answer"
                
                # 尝试匹配字母格式（密号_字母.jpg）
                elif pattern_letter.match(img_path.name):
                    match_letter = pattern_letter.match(img_path.name)
                    secret_code, suffix, _ = match_letter.groups()
                    question_id = None  # card类型没有question_id
                    img_type = f"card_{suffix}"  # card_a, card_c
                
                # 尝试匹配备份格式（密号_b.jpg）
                elif pattern_backup.match(img_path.name):
                    match_backup = pattern_backup.match(img_path.name)
                    secret_code, _ = match_backup.groups()
                    question_id = None  # 备份图片没有question_id
                    img_type = "card_b"
                
                # 都不匹配则跳过
                else:
                    logger.warning(f"文件名格式不匹配，已跳过: {img_path.name}")
                    continue
                
                # 获取或创建学生
                student_id = create_student_if_not_exists(db, exam_id, secret_code)
                
                # 插入图片记录
                _insert_image_record(
                    db=db,
                    exam_id=exam_id,
                    student_id=student_id,
                    img_type=img_type,
                    level1_dir=img_path.parent.parent.name,
                    level2_dir=img_path.parent.name,
                    img_path=img_path,
                    scan_root_path=dataset_root,
                    question_id=question_id,
                )

        logger.info(f"图片扫描与入库完成，共处理 {len(image_paths)} 张图片。")
    except Exception as e:
        logger.error(f"扫描和插入图片时发生严重错误: {e}", exc_info=True)
        raise # 向上抛出异常
    finally:
        db.close()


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
    
    # 获取图片记录
    img_row = db.conn.execute(
        """
        SELECT i.img_path, e.img_root_path 
        FROM images i 
        JOIN exams e ON i.exam_id = e.exam_id
        WHERE i.exam_id = ? AND i.student_id = ? AND i.question_id = ?
        ORDER BY i.img_path
        LIMIT 1
        """,
        (exam_id, student_id, question_id)
    ).fetchone()
    
    db.close()
    
    if not img_row:
        return None
        
    img_relative_path, img_root_path = img_row
    if img_root_path:
        return str(Path(img_root_path) / img_relative_path)
    else:
        # Fallback for older data where img_root_path might not be set
        return img_relative_path


def list_images_for_question_by_student(exam_id: str, student_id: int, question_id: int) -> List[Dict]:
    """
    为一个学生的一道特定题目查询图片记录。
    这是一个更精确的查询，用于替代在内存中对 `list_images_by_exam` 的结果进行过滤。

    Args:
        exam_id: 考试ID。
        student_id: 学生ID。
        question_id: 题目ID。

    Returns:
        一个包含匹配图片信息的字典列表。
    """
    db = _get_db()
    query = """
        SELECT id, exam_id, student_id, img_type, level1_dir, level2_dir, question_id, img_path
        FROM images
        WHERE exam_id = ? AND student_id = ? AND question_id = ?
        ORDER BY img_path
    """
    try:
        cursor = db.conn.cursor()
        cursor.execute(query, (exam_id, student_id, question_id))
        rows = cursor.fetchall()

        columns = [description[0] for description in cursor.description]
        results = [dict(zip(columns, row)) for row in rows]
        
        return results if results else []
    except Exception as e:
        logger.error(f"为学生 '{student_id}' 的题目 '{question_id}' 查询图片时出错: {e}", exc_info=True)
        return []
    finally:
        db.close() 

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
    """
    向数据库中插入单条图片记录的公开接口。
    
    Args:
        exam_id (str): 考试ID。
        student_id (int): 学生ID。
        img_type (str): 图片类型。
        level1_dir (str): 一级目录名。
        level2_dir (str): 二级目录名。
        img_path (Path): 图片的完整路径。
        scan_root_path (Path): 用于计算相对路径的扫描根目录。
        question_id (Optional[int], optional): 题目ID。Defaults to None.
    """
    db = _get_db()
    try:
        with db.conn:
            _insert_image_record(
                db=db,
                exam_id=exam_id,
                student_id=student_id,
                img_type=img_type,
                level1_dir=level1_dir,
                level2_dir=level2_dir,
                img_path=img_path,
                scan_root_path=scan_root_path,
                question_id=question_id,
            )
    except Exception as e:
        logger.error(f"插入单条图片记录时出错: {e}", exc_info=True)
        # 根据需要可以决定是否向上抛出异常
    finally:
        db.close() 