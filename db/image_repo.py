"""image_repo.py
图片路径相关操作。
"""
from __future__ import annotations
import logging
import re
from pathlib import Path
from typing import List, Dict, Optional
import os

from .manager import DatabaseManager
from . import DB_PATH
from .student_repo import create_student_if_not_exists

logger = logging.getLogger(__name__)

# 加载环境变量并规范化本地图片根路径
from dotenv import load_dotenv
load_dotenv()
LOCAL_IMAGE_ROOT = os.getenv("LOCAL_IMAGE_ROOT", "/data/lzx/images").rstrip("/")

__all__ = [
    "list_images_by_exam",
    "list_images_by_student",
    "get_student_question_image",
    "get_student_original_image",
    "insert_image_record",
    "scan_and_insert_images",
    "get_unrecognized_images",
    "batch_get_student_question_image",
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
    """
    根据考试ID、学生密号和题号获取图片路径。
    使用 JOIN 查询优化性能，一次性从数据库获取所有需要的信息。
    
    Args:
        exam_id: 考试ID
        secret_code: 学生密号
        question_id: 题号
        
    Returns:
        图片的完整路径，如果未找到返回None
    """
    db = _get_db()
    
    query = """
        SELECT
            e.img_root_path,
            i.img_path
        FROM
            images AS i
        JOIN
            students AS s ON i.student_id = s.id
        JOIN
            exams AS e ON i.exam_id = e.exam_id
        WHERE
            i.exam_id = ? AND s.secret_code = ? AND i.question_id = ?
    """
    
    try:
        row = db.conn.execute(query, (exam_id, secret_code, question_id)).fetchone()
        
        if row and row[0] and row[1]:
            img_root_path = Path(row[0])
            img_path = row[1]
            return str(img_root_path / img_path)
            
        return None
    finally:
        db.close()


def batch_get_student_question_image_urls(
    exam_id: str, student_secret_codes: List[str], question_id: int
) -> Dict[str, str]:
    """
    批量获取多个学生针对同一题目的图片URL。
    使用单次数据库查询优化性能。

    Args:
        exam_id: 考试ID。
        student_secret_codes: 学生密号列表。
        question_id: 题目ID。

    Returns:
        一个字典，映射 secret_code 到图片URL。
    """
    if not student_secret_codes:
        return {}

    import os
    img_base = os.getenv("FASTAPI_BASE", "http://localhost:8088")
    
    db = _get_db()
    # 创建参数占位符, e.g., (?, ?, ?)
    placeholders = ",".join("?" for _ in student_secret_codes)
    query = f"""
        SELECT
            s.secret_code,
            e.img_root_path,
            i.img_path
        FROM
            images AS i
        JOIN
            students AS s ON i.student_id = s.id
        JOIN
            exams AS e ON i.exam_id = e.exam_id
        WHERE
            i.exam_id = ? AND i.question_id = ? AND s.secret_code IN ({placeholders})
    """
    params = [exam_id, question_id] + student_secret_codes

    try:
        cursor = db.conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()

        url_map = {}
        for row in rows:
            secret_code, img_root_path, img_path = row
            if img_root_path and img_path:
                full_path = str(Path(img_root_path) / img_path)
                # 构建URL
                relative_path = full_path.replace(LOCAL_IMAGE_ROOT, "/static", 1)
                url_map[secret_code] = f"{img_base}{relative_path}"
        
        return url_map
    except Exception as e:
        logger.error(f"批量获取图片URL失败 (exam_id={exam_id}, q_id={question_id}): {e}", exc_info=True)
        return {}
    finally:
        db.close()


def batch_get_student_question_image(
    exam_id: str, question_id: int, student_ids: List[int]
) -> Dict[int, str]:
    """
    批量获取多个学生针对同一题目的图片路径。
    使用单次数据库查询优化性能。

    Args:
        exam_id: 考试ID。
        question_id: 题目ID。
        student_ids: 学生ID列表。

    Returns:
        一个字典，映射 student_id 到图片的完整绝对路径。
    """
    if not student_ids:
        return {}

    db = _get_db()
    # 创建参数占位符, e.g., (?, ?, ?)
    placeholders = ",".join("?" for _ in student_ids)
    query = f"""
        SELECT
            s.id,
            e.img_root_path,
            i.img_path
        FROM
            images AS i
        JOIN
            students AS s ON i.student_id = s.id
        JOIN
            exams AS e ON i.exam_id = e.exam_id
        WHERE
            i.exam_id = ? AND i.question_id = ? AND s.id IN ({placeholders})
    """
    params = [exam_id, question_id] + student_ids

    try:
        cursor = db.conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()

        path_map = {}
        for row in rows:
            student_id, img_root_path, img_path = row
            if img_root_path and img_path:
                full_path = str(Path(img_root_path) / img_path)
                path_map[student_id] = full_path
        
        return path_map
    except Exception as e:
        logger.error(f"批量获取图片路径失败 (exam_id={exam_id}, q_id={question_id}): {e}", exc_info=True)
        return {}
    finally:
        db.close()


def get_student_original_image(exam_id: str, secret_code: str) -> str | None:
    """
    根据考试ID和学生密号获取原图片路径（密号_b.jpg）。
    
    Args:
        exam_id: 考试ID
        secret_code: 学生密号
        
    Returns:
        原图片的完整路径，如果未找到返回None
    """
    db = _get_db()
    
    query = """
        SELECT
            e.img_root_path,
            i.img_path
        FROM
            images AS i
        JOIN
            students AS s ON i.student_id = s.id
        JOIN
            exams AS e ON i.exam_id = e.exam_id
        WHERE
            i.exam_id = ? AND s.secret_code = ? AND i.img_type = 'card_b'
    """
    
    try:
        row = db.conn.execute(query, (exam_id, secret_code)).fetchone()
        
        if row and row[0] and row[1]:
            img_root_path = Path(row[0])
            img_path = row[1]
            return str(img_root_path / img_path)
            
        return None
    finally:
        db.close()


def get_unrecognized_images(exam_id: str, question_id: Optional[int] = None) -> List[Dict]:
    """
    查询指定考试中未识别的图片路径列表。
    
    未识别的图片定义为：
    1. 在images表中存在且img_type为'answer'的图片
    2. 在results表中没有对应的recognized_text记录，或者recognized_text为空
    
    Args:
        exam_id: 考试ID
        question_id: 可选的题目ID筛选参数，如果提供则只查询该题目的未识别图片
        
    Returns:
        包含未识别图片信息的字典列表，每个字典包含：
        - id: 图片记录主键ID
        - exam_id: 考试ID
        - student_id: 学生ID  
        - question_id: 题号
        - full_path: 图片完整路径
        - question_type: 题目类型
    """
    logger.debug(f"开始查询考试 '{exam_id}' 中未识别的图片，题目ID筛选: {question_id}")
    
    db = _get_db()
    
    # 构建基础查询语句
    base_query = """
        SELECT 
            i.id,
            i.exam_id,
            i.student_id,
            i.question_id,
            i.img_path,
            e.img_root_path,
            q.question_type
        FROM images i
        JOIN exams e ON i.exam_id = e.exam_id
        JOIN questions q ON i.exam_id = q.exam_id AND i.question_id = q.question_id
        LEFT JOIN results r ON i.exam_id = r.exam_id 
            AND i.student_id = r.student_id 
            AND i.question_id = r.question_id
        WHERE i.exam_id = ? 
            AND i.img_type = 'answer'
            AND (r.recognized_text IS NULL OR r.recognized_text = '')
    """
    
    # 根据是否有question_id筛选条件构建完整查询
    if question_id is not None:
        query = base_query + " AND i.question_id = ? ORDER BY i.student_id, i.question_id"
        params = (exam_id, question_id)
    else:
        query = base_query + " ORDER BY i.student_id, i.question_id"
        params = (exam_id,)
    
    try:
        cursor = db.conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()
        
        results = []
        for row in rows:
            id, exam_id, student_id, question_id, img_path, img_root_path, question_type = row
            
            # 构建完整路径
            full_path = str(Path(img_root_path) / img_path) if img_root_path and img_path else None
            
            results.append({
                "id": id,
                "exam_id": exam_id,
                "student_id": student_id,
                "question_id": question_id,
                "question_type": question_type,
                "full_path": full_path
            })
        
        logger.debug(f"查询到 {len(results)} 张未识别的图片")
        return results
        
    except Exception as e:
        logger.error(f"查询未识别图片时出错: {e}", exc_info=True)
        return []
    finally:
        db.close()


def get_unrecognized_count(exam_id: str, question_id: Optional[int] = None) -> int:
    """
    仅查询指定考试下未识别图片的数量。
    
    Args:
        exam_id: 考试ID
        question_id: 可选的题目ID筛选参数
        
    Returns:
        未识别图片的数量
    """
    logger.debug(f"查询未识别图片数量: exam_id={exam_id}, question_id={question_id}")
    
    db = _get_db()
    
    base_query = """
        SELECT COUNT(1)
        FROM images i
        JOIN questions q ON i.exam_id = q.exam_id AND i.question_id = q.question_id
        LEFT JOIN results r ON i.exam_id = r.exam_id 
            AND i.student_id = r.student_id 
            AND i.question_id = r.question_id
        WHERE i.exam_id = ? 
            AND i.img_type = 'answer'
            AND (r.recognized_text IS NULL OR r.recognized_text = '')
    """
    
    if question_id is not None:
        query = base_query + " AND i.question_id = ?"
        params = (exam_id, question_id)
    else:
        query = base_query
        params = (exam_id,)
        
    try:
        cursor = db.conn.cursor()
        cursor.execute(query, params)
        row = cursor.fetchone()
        count = row[0] if row else 0
        return count
    except Exception as e:
        logger.error(f"查询未识别图片数量时出错: {e}", exc_info=True)
        return 0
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


def scan_and_insert_images(exam_id: str, scan_root_path: Path) -> int:
    """
    扫描指定目录，解析文件名，并将图片信息批量入库。
    
    Args:
        exam_id: 考试ID。
        scan_root_path: 要扫描的图片根目录。
        
    Returns:
        成功入库的图片数量。
    """
    logger.info(f"开始扫描并入库图片: exam_id='{exam_id}', path='{scan_root_path}'")
    
    # 正则表达式用于从文件名解析 密号 和 题号
    # 0232011401_13.jpg -> 密号=0232011401, 题号=13
    # 0232011401_0.jpg -> 密号=0232011401, info
    # 0232011401_a.jpg -> 密号=0232011401, card_a
    # 0232011401_b.jpg -> 密号=0232011401, card_b (原图片)
    filename_pattern = re.compile(r"(\w+)_(\d+|[abc])\.(jpg|jpeg|png)$", re.IGNORECASE)
    
    image_paths = list(scan_root_path.rglob("*.jpg"))
    image_paths.extend(list(scan_root_path.rglob("*.jpeg")))
    image_paths.extend(list(scan_root_path.rglob("*.png")))
    
    if not image_paths:
        logger.warning(f"在目录 '{scan_root_path}' 中未找到任何图片文件。")
        return 0
    
    count = 0
    db = _get_db()
    with db.conn:
        for img_path in image_paths:
            match = filename_pattern.search(img_path.name)
            if not match:
                logger.debug(f"跳过不匹配的文件: {img_path.name}")
                continue

            secret_code, qid_str, _ = match.groups()
            
            # 获取目录层级
            try:
                relative_to_root = img_path.relative_to(scan_root_path)
                level1_dir = relative_to_root.parts[0] if len(relative_to_root.parts) > 1 else ""
                level2_dir = relative_to_root.parts[1] if len(relative_to_root.parts) > 2 else ""
            except ValueError:
                level1_dir, level2_dir = "", ""

            # 获取学生ID
            student_id = create_student_if_not_exists(db, exam_id, secret_code)

            # 解析题号和图片类型
            if qid_str.isdigit():
                question_id = int(qid_str)
                img_type = "info" if question_id == 0 else "answer"
            elif qid_str == 'a':
                question_id = None
                img_type = "card_a"
            elif qid_str == 'b':
                question_id = None
                img_type = "card_b"
            elif qid_str == 'c':
                question_id = None
                img_type = "card_c"
            else:
                continue

            # 插入数据库
            _insert_image_record(
                db=db,
                exam_id=exam_id,
                student_id=student_id,
                img_type=img_type,
                level1_dir=level1_dir,
                level2_dir=level2_dir,
                question_id=question_id,
                img_path=str(img_path.relative_to(scan_root_path)),
            )
            count += 1
            if count % 100 == 0:
                logger.info(f"已处理 {count} 张图片...")

    db.close()
    logger.info(f"图片入库完成，共处理 {count} 张图片。")
    return count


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