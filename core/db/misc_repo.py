"""misc_repo.py
其他通用查询或统计。
"""
import logging
from .manager import DatabaseManager
from . import DB_PATH
from typing import Dict

__all__ = [
    "initialize_database",
    "get_database_stats",
    "deduplicate_images_for_exam",
    "clear_exam_results",
    "clear_exam_data",
    "reset_table",
]

logger = logging.getLogger(__name__)


# ==================== Scripts 脚本相关 ====================

def initialize_database():
    """
    初始化数据库。
    如果数据库文件或表不存在，此函数将创建它们。
    """
    logger.info("正在初始化数据库...")
    db = _get_db()
    db.close()
    logger.info(f"数据库已成功初始化于: {DB_PATH}")


def get_database_stats() -> Dict[str, int]:
    """
    获取数据库的全局统计信息。
    
    Returns:
        一个包含各项统计数据的字典，例如：
        {
            "total_exams": 5,
            "total_questions": 150,
            "total_students": 300,
            "total_images": 2500,
            "total_results": 2480
        }
    """
    db = _get_db()
    stats = {}
    tables_to_count = ["exams", "questions", "students", "images", "results"]
    
    try:
        for table in tables_to_count:
            query = f"SELECT COUNT(*) FROM {table}"
            count = db.conn.execute(query).fetchone()[0]
            stats[f"total_{table}"] = count
        
        logger.info(f"数据库统计信息获取成功: {stats}")
        return stats
    except Exception as e:
        logger.error(f"获取数据库统计信息时发生错误: {e}", exc_info=True)
        return {f"total_{t}": 0 for t in tables_to_count}
    finally:
        db.close()


def deduplicate_images_for_exam(exam_id: str) -> int:
    """
    为指定考试删除 images 表中的重复记录。
    重复记录的定义是：具有相同的 exam_id 和 img_path。
    该函数会保留每组重复记录中 id 最小的一条。

    Args:
        exam_id (str): 需要清理的考试ID。

    Returns:
        int: 被删除的重复记录数量。
    """
    db = _get_db()
    
    query = """
        DELETE FROM images
        WHERE id NOT IN (
            SELECT MIN(id)
            FROM images
            WHERE exam_id = ?
            GROUP BY exam_id, img_path
        ) AND exam_id = ?;
    """
    
    try:
        with db.conn:
            logger.info(f"正在为考试 '{exam_id}' 查询重复图片记录...")
            cursor = db.conn.execute(query, (exam_id, exam_id))
            deleted_count = cursor.rowcount
            logger.info(f"成功删除 {deleted_count} 条重复图片记录。")
            
        return deleted_count
    except Exception as e:
        logger.error(f"为考试 '{exam_id}' 清理重复图片时发生错误: {e}", exc_info=True)
        return 0
    finally:
        db.close() 


def clear_exam_results(exam_id: str):
    """
    根据考试ID，仅清除该考试的所有识别和评分结果。
    此操作会删除 'results' 表中所有与该 exam_id 相关的记录。

    Args:
        exam_id (str): 需要被清除结果的考试ID。
    """
    logger.warning(f"即将清除考试 '{exam_id}' 的所有识别和评分结果 (results)...")
    db = _get_db()
    
    try:
        with db.conn:
            exam_exists = db.conn.execute("SELECT 1 FROM exams WHERE exam_id = ?", (exam_id,)).fetchone()
            if not exam_exists:
                logger.warning(f"考试ID '{exam_id}' 不存在，无需清除结果。")
                return

            logger.info(f"正在从表 'results' 中删除与 exam_id='{exam_id}' 相关的数据...")
            cursor = db.conn.execute("DELETE FROM results WHERE exam_id = ?", (exam_id,))
            logger.info(f"成功删除 {cursor.rowcount} 条结果记录。")
                
        logger.info(f"已成功清除考试 '{exam_id}' 的所有结果。")

    except Exception as e:
        logger.error(f"清除考试 '{exam_id}' 结果时发生错误: {e}", exc_info=True)
        raise
    finally:
        db.close()


def clear_exam_data(exam_id: str):
    """
    根据考试ID，清除一场考试的所有动态数据（学生、图片、结果）。
    此操作会保留试卷定义本身（题目、分值等），以便重新进行扫描和阅卷。
    
    Args:
        exam_id (str): 需要被清除数据的考试ID。
    """
    logger.warning(f"即将清除考试 '{exam_id}' 的所有动态关联数据（学生、图片、结果）...")
    db = _get_db()
    
    tables_to_clear = ["results", "images", "students"]
    
    try:
        with db.conn:
            # 检查考试是否存在
            exam_exists = db.conn.execute("SELECT 1 FROM exams WHERE exam_id = ?", (exam_id,)).fetchone()
            if not exam_exists:
                logger.warning(f"考试ID '{exam_id}' 不存在，无需清除数据。")
                return

            for table in tables_to_clear:
                logger.info(f"正在从表 '{table}' 中删除与 exam_id='{exam_id}' 相关的数据...")
                cursor = db.conn.execute(f"DELETE FROM {table} WHERE exam_id = ?", (exam_id,))
                logger.info(f"成功删除 {cursor.rowcount} 条记录。")
                
        logger.info(f"已成功清除考试 '{exam_id}' 的所有动态数据。")

    except Exception as e:
        logger.error(f"清除考试 '{exam_id}' 数据时发生错误: {e}", exc_info=True)
        raise
    finally:
        db.close()

def reset_table(table_name: str):
    """
    警告：危险操作！
    清空指定表的所有数据，并重置其自增ID计数器。
    """
    db = _get_db()
    cursor = db.conn.cursor()
    
    # 检查表名，防止SQL注入
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
    if cursor.fetchone() is None:
        raise ValueError(f"表 '{table_name}' 不存在。")

    logger.warning(f"正在清空表 '{table_name}' 的所有数据...")
    cursor.execute(f"DELETE FROM {table_name}")
    
    # 重置 sqlite_sequence 表中对应表的计数器
    logger.warning(f"正在重置表 '{table_name}' 的自增ID计数器...")
    cursor.execute("DELETE FROM sqlite_sequence WHERE name=?", (table_name,))
    
    db.conn.commit()
    db.close()
    logger.info(f"表 '{table_name}' 已成功重置。")


# ==================== 内部辅助函数 ====================

def _get_db() -> DatabaseManager:
    return DatabaseManager(DB_PATH)