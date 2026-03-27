"""result_repo.py
OCR 与阅卷结果相关操作。
"""
from __future__ import annotations
import logging
import os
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
    "get_results_by_student_ids",
    "get_results_by_question",
    "get_ungraded_results",
    "get_results_with_user_info",
    "get_student_completion_status",
    "get_manual_score_for_student_question",
    "get_results_by_compatison",

]

logger = logging.getLogger(__name__)

# 加载环境变量并规范化本地图片根路径
from dotenv import load_dotenv
load_dotenv()
LOCAL_IMAGE_ROOT = os.getenv("LOCAL_IMAGE_ROOT", "/data/lzx/images").rstrip("/")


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

def get_results_by_student_ids(exam_id: str, student_secret_codes: List[str], question_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    根据学生密号列表获取学生详细结果信息，用于质检审核页面
    
    Args:
        exam_id: 考试ID
        student_secret_codes: 学生密号列表
        question_id: 题目ID，如果提供则只返回指定题目的结果
        
    Returns:
        学生结果信息列表，每个学生包含基本信息和指定题目的结果（含image_url）
    """
    logger.debug(f"根据密号列表获取学生结果: E{exam_id}, 学生数={len(student_secret_codes)}, 题目ID={question_id or '全部'}")
    
    if not student_secret_codes:
        return []
    
    db = _get_db()
    try:
        # 构建IN查询的占位符
        secret_placeholders = ','.join(['?' for _ in student_secret_codes])
        
        # 构建题目筛选条件和参数
        question_filter = ""
        params = [exam_id] + student_secret_codes
        if question_id:
            question_filter = f" AND (r.question_id = ? OR r.question_id IS NULL)"
            params.append(question_id)
        
        # 查询学生基本信息和指定题目结果
        sql = f"""
        SELECT 
            s.id as student_id,
            s.secret_code,
            s.total_score,
            r.question_id,
            r.recognized_text,
            r.score,
            r.grader_comment,
            r.created_at,
            r.updated_at
        FROM students s
        LEFT JOIN results r ON s.exam_id = r.exam_id AND s.id = r.student_id
        WHERE s.exam_id = ? AND s.secret_code IN ({secret_placeholders}){question_filter}
        ORDER BY s.secret_code, r.question_id
        """
        
        rows = db.conn.execute(sql, params).fetchall()
        
        # 按学生分组组织数据
        students_dict = {}
        for row in rows:
            student_id = row[0]
            secret_code = row[1]
            total_score = row[2]
            result_question_id = row[3]
            
            if student_id not in students_dict:
                students_dict[student_id] = {
                    "id": student_id,
                    "secret_code": secret_code,
                    "total_score": total_score,
                    "results": []
                }
            
            # 如果有题目结果，添加到results中
            if result_question_id is not None:
                students_dict[student_id]["results"].append({
                    "question_id": result_question_id,
                    "recognized_text": row[4],
                    "score": row[5],
                    "grader_comment": row[6],
                    "created_at": row[7],
                    "updated_at": row[8]
                })
        
        # 批量添加image_url（使用批量查询方法）
        if question_id and students_dict:
            _add_image_urls_to_results_batch(exam_id, students_dict, question_id)
        
        # 转换为列表并按密号排序
        result = list(students_dict.values())
        result.sort(key=lambda x: x["secret_code"])
        
        logger.info(f"成功获取{len(result)}个学生的结果信息")
        return result
        
    except Exception as e:
        logger.error(f"根据密号列表获取学生结果失败: E{exam_id}, 错误: {e}", exc_info=True)
        raise
    finally:
        db.close()


def _add_image_urls_to_results_batch(exam_id: str, students_dict: Dict[int, Dict[str, Any]], question_id: int):
    """
    批量为学生结果添加image_url，使用批量查询优化性能
    
    Args:
        exam_id: 考试ID
        students_dict: 学生数据字典，会直接修改其中的results
        question_id: 题目ID
    """
    try:
        import os
        from db.image_repo import batch_get_student_question_image
        
        # 提取所有学生ID
        student_ids = list(students_dict.keys())
        
        # 批量查询图片路径
        image_path_map = batch_get_student_question_image(exam_id, question_id, student_ids)
        
        # 获取基础URL
        img_base = os.getenv("FASTAPI_BASE", "http://localhost:8088")
        
        # 为每个学生的结果添加image_url
        for student_id, student_data in students_dict.items():
            for result in student_data["results"]:
                if result["question_id"] == question_id:
                    # 获取图片路径并转换为URL
                    image_path = image_path_map.get(student_id)
                    if image_path:
                        # 将路径转换为URL格式
                        image_url = str(image_path).replace(LOCAL_IMAGE_ROOT, "/static", 1)
                        result["image_url"] = f"{img_base}{image_url}"
                    else:
                        result["image_url"] = None
                    
    except Exception as e:
        logger.error(f"批量添加image_url失败: {e}", exc_info=True)


def get_results_by_compatison(
    exam_id: str,
    comparison_type: Optional[str] = None,
    compare_flags: Optional[List[int]] = None,
    question_ids: Optional[List[int]] = None,
    secret_codes: Optional[List[str]] = None,
    page: int = 1,
    page_size: int = 20,
    order_by: str = "secret_code",
    order_desc: bool = False
) -> Dict[str, Any]:
    """
    根据质检对比筛选条件获取学生的精简信息（分页）。

    仅返回必要字段以减少传输体积，并提供分页信息：
    - items: 每项包含 `exam_id`, `question_id`, `student_id`, `secret_code`
    - pagination: 分页结构（current_page, page_size, total_records, total_pages, has_next, has_prev）

    参数与统计仓库的 `get_quality_comparison_data_fast` 保持一致，避免上层代码改动。

    Args:
        exam_id: 试卷ID
        comparison_type: 对比类型（'total' 或 'item' 或 None）
        compare_flags: 对比标志筛选（列表）
        question_ids: 题目ID筛选（列表）
        secret_codes: 学生密号筛选（列表）
        page: 页码（从1开始）
        page_size: 每页条数
        order_by: 排序字段（默认以密号）
        order_desc: 是否降序

    Returns:
        包含精简数据的字典：{"items": List[Dict], "pagination": Dict}

    Notes:
        - 避免 N+1 查询：对当前页所有密号一次性映射为 student_id。
        - "total" 对比类型时，question_id 为 None。
    """
    logger.debug(
        f"获取质检对比精简数据: exam_id={exam_id}, type={comparison_type}, flags={compare_flags}, qids={question_ids}, page={page}, size={page_size}"
    )

    # 1) 复用高性能分页查询，获取当前页的密号与题号
    try:
        from .stats_repo import get_quality_comparison_data_fast
        base_data = get_quality_comparison_data_fast(
            exam_id=exam_id,
            comparison_type=comparison_type,
            compare_flags=compare_flags,
            question_ids=question_ids,
            secret_codes=secret_codes,
            page=page,
            page_size=page_size,
            order_by=order_by,
            order_desc=order_desc,
        )
    except Exception as e:
        logger.error(f"质量对比分页查询失败: {e}", exc_info=True)
        raise

    items = base_data.get("items", []) if isinstance(base_data, dict) else []
    pagination = base_data.get("pagination", {}) if isinstance(base_data, dict) else {}

    # 2) 批量密号 -> 学生ID 映射，避免逐条查询
    secret_list = [it.get("secret_code") for it in items if it.get("secret_code")]
    secret_list = list(dict.fromkeys(secret_list))  # 去重且保留顺序

    secret_to_id: Dict[str, Optional[int]] = {}
    if secret_list:
        db = _get_db()
        try:
            placeholders = ",".join(["?"] * len(secret_list))
            sql = f"SELECT id, secret_code FROM students WHERE exam_id = ? AND secret_code IN ({placeholders})"
            params = [exam_id] + secret_list
            rows = db.conn.execute(sql, params).fetchall()
            secret_to_id = {row[1]: row[0] for row in rows}
        except Exception as e:
            logger.error(f"批量映射密号到学生ID失败: {e}", exc_info=True)
        finally:
            db.close()

    # 3) 生成精简 items 列表
    slim_items = []
    for it in items:
        code = it.get("secret_code")
        slim_items.append({
            "exam_id": exam_id,
            "question_id": it.get("question_id"),
            "student_id": secret_to_id.get(code),
            "secret_code": code,
        })

    logger.info(f"返回质检对比精简数据: {len(slim_items)} 条，page={pagination.get('current_page')} size={pagination.get('page_size')}")
    return {
        "items": slim_items,
        "pagination": pagination,
    }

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

def get_results_by_question(exam_id: str, question_id: int, page: int = 1, page_size: int = 50, score: Optional[float] = None, text_filter: Optional[str] = None) -> (Optional[list], int):
    """
    分页获取单个题目的所有学生作答结果。
    
    Args:
        exam_id: 考试ID
        question_id: 题目ID
        page: 页码 (从1开始)
        page_size: 每页数量
        score: 可选的分数筛选条件，如果提供则只返回该分数的结果
        text_filter: 可选的识别文本模糊筛选，按 recognized_text 进行 LIKE 匹配
        
    Returns:
        一个元组，包含 (结果列表, 总记录数)
    """
    logger.debug(f"分页获取题目结果: E{exam_id}-Q{question_id}, Page{page}, Size{page_size}, Score{score}, TextFilter={text_filter}")
    
    offset = (page - 1) * page_size
    
    # 构建WHERE条件和参数
    where_conditions = ["r.exam_id = ?", "r.question_id = ?"]
    params = [exam_id, question_id]
    
    if score is not None:
        where_conditions.append("r.score = ?")
        params.append(score)
    
    if text_filter:
        where_conditions.append("r.recognized_text LIKE ?")
        params.append(f"%{text_filter}%")
    
    where_clause = " AND ".join(where_conditions)
    
    db = _get_db()
    try:
        # 首先获取总记录数 (增加JOIN确保数据一致性)
        count_sql = f"""
        SELECT COUNT(r.id) 
        FROM results r
        JOIN students s ON r.student_id = s.id AND r.exam_id = s.exam_id
        WHERE {where_clause}
        """
        total_records = db.conn.execute(count_sql, params).fetchone()[0]
        
        if total_records == 0:
            return None, 0

        # 然后获取分页数据 (增加JOIN确保数据一致性)
        sql = f"""
        SELECT r.student_id, s.secret_code, r.recognized_text, r.score, r.grader_comment
        FROM results r
        JOIN students s ON r.student_id = s.id AND r.exam_id = s.exam_id
        WHERE {where_clause}
        ORDER BY s.id
        LIMIT ? OFFSET ?
        """
        rows = db.conn.execute(sql, params + [page_size, offset]).fetchall()
        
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
        else:
            # 插入新记录
            db.conn.execute(
                """INSERT INTO results (exam_id, student_id, question_id, recognized_text, created_by, updated_by, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, datetime('now', '+8 hours'), datetime('now', '+8 hours'))""",
                (result.exam_id, result.student_id, result.question_id, result.recognized_text, user_id, user_id)
            )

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

def get_ungraded_results(exam_id: str, question_id: Optional[int] = None) -> List[dict]:
    """
    查询指定考试下，results表中未评分（score和grader_comment均为空或NULL）的题目。
    
    Args:
        exam_id: 考试ID。
        question_id: 可选的题目ID筛选参数，如果提供则只查询该题目的未评分结果
    
    Returns:
        字典列表，每个字典包含 student_id, question_id, question_type, recognized_text。
    """
    logger.debug(f"查询未评分结果: exam_id={exam_id}, question_id={question_id}")
    db = _get_db()
    try:
        # 构建基础查询语句
        base_query = """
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
        """
        
        # 根据是否有question_id筛选条件构建完整查询
        if question_id is not None:
            query = base_query + " AND r.question_id = ? ORDER BY r.student_id, r.question_id"
            params = (exam_id, question_id)
        else:
            query = base_query + " ORDER BY r.student_id, r.question_id"
            params = (exam_id,)
            
        cursor = db.conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()
        results = []
        for row in rows:
            results.append({
                "student_id": row[0],
                "question_id": row[1],
                "question_type": row[2],
                "recognized_text": row[3],
            })
        logger.info(f"查询到 {len(results)} 条未评分记录")
        return results
    except Exception as e:
        logger.error(f"查询未评分结果时出错: {e}", exc_info=True)
        return []
    finally:
        db.close()

def get_ungraded_count(exam_id: str, question_id: Optional[int] = None) -> int:
    """
    仅查询指定考试下未评分数据的数量。
    
    Args:
        exam_id: 考试ID。
        question_id: 可选的题目ID筛选参数
    
    Returns:
        未评分记录的数量。
    """
    logger.debug(f"查询未评分结果数量: exam_id={exam_id}, question_id={question_id}")
    db = _get_db()
    try:
        base_query = """
            SELECT COUNT(1)
            FROM results r
            WHERE r.exam_id = ?
              AND (r.score IS NULL)
              AND (r.grader_comment IS NULL OR r.grader_comment = '')
        """
        
        if question_id is not None:
            query = base_query + " AND r.question_id = ?"
            params = (exam_id, question_id)
        else:
            query = base_query
            params = (exam_id,)
            
        cursor = db.conn.cursor()
        cursor.execute(query, params)
        row = cursor.fetchone()
        count = row[0] if row else 0
        return count
    except Exception as e:
        logger.error(f"查询未评分结果数量时出错: {e}", exc_info=True)
        return 0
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