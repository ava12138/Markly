"""misc_repo.py
其他通用查询或统计。
"""
import logging
from .manager import DatabaseManager
from . import DB_PATH
from typing import Dict, Optional

__all__ = [
    "initialize_database",
    "get_database_stats",
    "deduplicate_images_for_exam",
    "clear_exam_results",
    "clear_exam_data",
    "clear_mismatched_results_for_quality_comparison",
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

def clear_mismatched_question_results(exam_id: str = None) -> int:
    """
    删除 results 表中 recognized_text 字段包含任务ID不匹配内容的数据。
    这些数据通常包含"题目"、"题号"、"不匹配"、"mismatch"等关键词。
    
    Args:
        exam_id (str, optional): 指定考试ID，如果为None则清理所有考试的数据。
    
    Returns:
        int: 被删除的记录数量。
    """
    db = _get_db()
    
    # 定义可能包含任务ID不匹配信息的关键词
    mismatch_keywords = [
        "题目", "题号", "不匹配", "mismatch", "题目ID", "题号不匹配",
        "question", "id", "mismatch", "不匹配", "错误", "error"
    ]
    
    # 构建查询条件
    conditions = []
    params = []
    
    for keyword in mismatch_keywords:
        conditions.append("recognized_text LIKE ?")
        params.append(f"%{keyword}%")
    
    where_clause = " OR ".join(conditions)
    
    if exam_id:
        where_clause = f"({where_clause}) AND exam_id = ?"
        params.append(exam_id)
    
    query = f"""
        DELETE FROM results 
        WHERE {where_clause}
    """
    
    try:
        with db.conn:
            logger.warning(f"正在清理任务ID不匹配的识别结果...")
            if exam_id:
                logger.warning(f"考试ID: {exam_id}")
            
            # 先查询要删除的记录数量
            count_query = f"SELECT COUNT(*) FROM results WHERE {where_clause}"
            cursor = db.conn.execute(count_query, params)
            count = cursor.fetchone()[0]
            
            if count == 0:
                logger.info("没有找到需要清理的任务ID不匹配数据。")
                return 0
            
            logger.warning(f"找到 {count} 条任务ID不匹配的记录，即将删除...")
            
            # 执行删除操作
            cursor = db.conn.execute(query, params)
            deleted_count = cursor.rowcount
            
            logger.info(f"成功删除 {deleted_count} 条任务ID不匹配的识别结果。")
            return deleted_count
            
    except Exception as e:
        logger.error(f"清理任务ID不匹配数据时发生错误: {e}", exc_info=True)
        return 0
    finally:
        db.close()

def clear_scores_and_comments(exam_id: str, score: float = None, question_id: int = None, student_id: int = None) -> int:
    """
    批量清理 results 表中的 score 和 grader_comment 字段。
    支持按分数、题号、学生过滤，默认全部清理。
    Args:
        exam_id (str): 必须，考试ID。
        score (float, optional): 仅清理指定分数的记录。
        question_id (int, optional): 仅清理指定题号的记录。
        student_id (int, optional): 仅清理指定学生的记录。
    Returns:
        int: 受影响的记录数。
    """
    db = _get_db()
    where_clauses = ["exam_id = ?"]
    params = [exam_id]
    if score is not None:
        where_clauses.append("score = ?")
        params.append(score)
    if question_id is not None:
        where_clauses.append("question_id = ?")
        params.append(question_id)
    if student_id is not None:
        where_clauses.append("student_id = ?")
        params.append(student_id)
    where_sql = " AND ".join(where_clauses)
    sql = f"UPDATE results SET score = NULL, grader_comment = NULL WHERE {where_sql}"
    try:
        with db.conn:
            cursor = db.conn.execute(sql, params)
            affected = cursor.rowcount
            logger.info(f"清理 results 表: exam_id={exam_id}, score={score}, question_id={question_id}, student_id={student_id}，受影响记录数: {affected}")
            return affected
    except Exception as e:
        logger.error(f"清理 results 表 score/grader_comment 失败: {e}", exc_info=True)
        return 0
    finally:
        db.close()


def clear_mismatched_results_for_quality_comparison(exam_id: str, clear_recognition: bool = False) -> int:
    """
    根据质量对比结果，清空不一致的数据，以便重新识别和阅卷。
    
    Args:
        exam_id (str): 考试ID
        clear_recognition (bool): 是否同时清除识别内容
    
    Returns:
        int: 受影响的记录数
    """
    
    db = _get_db()
    try:
        with db.conn:
            # 获取质量对比数据
            from .stats_repo import get_item_score_pairs
            from utils.text_utils import calculate_dynamic_thresholds
            from db import list_questions_by_exam
            
            # 获取题目信息用于计算阈值
            questions = list_questions_by_exam(exam_id)
            _, item_thresholds = calculate_dynamic_thresholds(questions)
            
            item_score_pairs = get_item_score_pairs(exam_id)
            
            # 收集需要清空的题目信息
            items_to_clear = set()
            
            # 处理所有逐题不一致的数据
            total_rows = len(item_score_pairs)
            mismatch_count = 0
            threshold_examples = []
            
            # 检查是否有manual_scores数据
            manual_scores_count = db.conn.execute(
                "SELECT COUNT(*) FROM manual_scores WHERE exam_id = ?", 
                (exam_id,)
            ).fetchone()[0]
            logger.info(f"manual_scores表中该试卷的记录数: {manual_scores_count}")
            
            for row in item_score_pairs:
                manual = row.get("manual_score")
                ai = row.get("ai_score")
                
                # 处理NULL值
                if manual is None:
                    manual = 0
                if ai is None:
                    ai = 0
                
                diff = abs(manual - ai)
                
                # 获取该题的阈值
                question_id = int(row.get("question_id", 0))
                item_threshold = item_thresholds.get(question_id, 1.0)  # 默认阈值
                
                # 记录一些示例用于调试
                if len(threshold_examples) < 5:
                    threshold_examples.append({
                        "question_id": question_id,
                        "manual": manual,
                        "ai": ai,
                        "diff": diff,
                        "threshold": item_threshold,
                        "is_mismatch": diff > item_threshold,
                        "secret_code": row.get("secret_code")
                    })
                
                # 判断是否不一致
                if manual == 0 and ai > 0:  # 异常
                    mismatch_count += 1
                    secret_code = row.get("secret_code")
                    if secret_code and question_id:
                        # 获取学生ID
                        student_row = db.conn.execute(
                            "SELECT id FROM students WHERE exam_id = ? AND secret_code = ?",
                            (exam_id, secret_code)
                        ).fetchone()
                        if student_row:
                            student_id = student_row[0]
                            items_to_clear.add((student_id, question_id))
                elif diff > item_threshold:  # 不一致
                    mismatch_count += 1
                    secret_code = row.get("secret_code")
                    if secret_code and question_id:
                        # 获取学生ID
                        student_row = db.conn.execute(
                            "SELECT id FROM students WHERE exam_id = ? AND secret_code = ?",
                            (exam_id, secret_code)
                        ).fetchone()
                        if student_row:
                            student_id = student_row[0]
                            items_to_clear.add((student_id, question_id))
            
            logger.info(f"总数据条数: {total_rows}, 不一致条数: {mismatch_count}")
            logger.info(f"阈值示例: {threshold_examples}")
            logger.info(f"需要清空的记录数: {len(items_to_clear)}")
            logger.info(f"clear_recognition: {clear_recognition}")
            
            # 执行清空操作：根据clear_recognition参数决定清空内容
            affected_count = 0
            for student_id, question_id in items_to_clear:
                if clear_recognition:
                    # 同时清除识别内容和评分
                    cursor = db.conn.execute(
                        "UPDATE results SET recognized_text = NULL, score = NULL, grader_comment = NULL WHERE exam_id = ? AND student_id = ? AND question_id = ?",
                        (exam_id, student_id, question_id)
                    )
                else:
                    # 只清除评分，保留识别内容
                    cursor = db.conn.execute(
                        "UPDATE results SET score = NULL, grader_comment = NULL WHERE exam_id = ? AND student_id = ? AND question_id = ?",
                        (exam_id, student_id, question_id)
                    )
                affected_count += cursor.rowcount
            
            logger.info(f"成功清空 {affected_count} 条不一致的记录")
            return affected_count
            
    except Exception as e:
        logger.error(f"清空不一致数据失败: {e}", exc_info=True)
        return 0
    finally:
        db.close()

def clear_mismatched_results_with_filters(
    exam_id: str, 
    question_id: Optional[int] = None,
    compare_flag: Optional[int] = None,
    clear_recognition: bool = False
) -> int:
    """
    根据筛选条件清空不一致的数据，以便重新识别和阅卷。
    
    Args:
        exam_id (str): 考试ID
        question_id (Optional[int]): 题号筛选
        compare_flag (Optional[int]): 比对结果筛选 (0=不一致, 1=一致, 2=阈值内)
        clear_recognition (bool): 是否同时清除识别内容
    
    Returns:
        int: 受影响的记录数
    """
    
    db = _get_db()
    try:
        with db.conn:
            # 获取质量对比数据
            from .stats_repo import get_item_score_pairs
            from utils.text_utils import calculate_dynamic_thresholds
            from db import list_questions_by_exam
            
            # 获取题目信息用于计算阈值
            questions = list_questions_by_exam(exam_id)
            _, item_thresholds = calculate_dynamic_thresholds(questions)
            
            item_score_pairs = get_item_score_pairs(exam_id)
            
            # 收集需要清空的题目信息
            items_to_clear = set()
            
            # 处理所有逐题数据
            total_rows = len(item_score_pairs)
            mismatch_count = 0
            filtered_count = 0
            
            for row in item_score_pairs:
                manual = row.get("manual_score")
                ai = row.get("ai_score")
                
                # 处理NULL值
                if manual is None:
                    manual = 0
                if ai is None:
                    ai = 0
                
                diff = abs(manual - ai)
                
                # 获取该题的阈值
                current_question_id = int(row.get("question_id", 0))
                item_threshold = item_thresholds.get(current_question_id, 1.0)  # 默认阈值
                
                # 计算比对结果
                if manual == 0 and ai > 0:
                    current_compare_flag = 3  # 异常
                elif diff == 0:
                    current_compare_flag = 1  # 一致
                elif diff <= item_threshold:
                    current_compare_flag = 2  # 阈值内
                else:
                    current_compare_flag = 0  # 不一致
                
                # 应用筛选条件
                should_include = True
                
                # 题号筛选
                if question_id is not None and current_question_id != question_id:
                    should_include = False
                
                # 比对结果筛选
                if compare_flag is not None and current_compare_flag != compare_flag:
                    should_include = False
                
                if should_include:
                    filtered_count += 1
                    # 清理不一致和异常的数据
                    if current_compare_flag == 0 or current_compare_flag == 3:  # 不一致或异常
                        mismatch_count += 1
                        current_secret_code = row.get("secret_code")
                        if current_secret_code and current_question_id:
                            # 获取学生ID
                            student_row = db.conn.execute(
                                "SELECT id FROM students WHERE exam_id = ? AND secret_code = ?",
                                (exam_id, current_secret_code)
                            ).fetchone()
                            if student_row:
                                student_id = student_row[0]
                                items_to_clear.add((student_id, current_question_id))
            
            logger.info(f"总数据条数: {total_rows}, 符合筛选条件: {filtered_count}, 不一致条数: {mismatch_count}")
            logger.info(f"筛选条件: question_id={question_id}, compare_flag={compare_flag}, clear_recognition={clear_recognition}")
            logger.info(f"需要清空的记录数: {len(items_to_clear)}")
            
            # 执行清空操作：根据clear_recognition参数决定清空内容
            affected_count = 0
            for student_id, q_id in items_to_clear:
                if clear_recognition:
                    # 同时清除识别内容和评分
                    cursor = db.conn.execute(
                        "UPDATE results SET recognized_text = NULL, score = NULL, grader_comment = NULL WHERE exam_id = ? AND student_id = ? AND question_id = ?",
                        (exam_id, student_id, q_id)
                    )
                else:
                    # 只清除评分，保留识别内容
                    cursor = db.conn.execute(
                        "UPDATE results SET score = NULL, grader_comment = NULL WHERE exam_id = ? AND student_id = ? AND question_id = ?",
                        (exam_id, student_id, q_id)
                    )
                affected_count += cursor.rowcount
            
            logger.info(f"成功清空 {affected_count} 条不一致的记录")
            return affected_count
            
    except Exception as e:
        logger.error(f"清空不一致数据失败: {e}", exc_info=True)
        return 0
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