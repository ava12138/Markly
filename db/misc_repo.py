"""misc_repo.py
其他通用查询或统计。
"""
import logging
from .manager import DatabaseManager
from . import DB_PATH
from typing import Dict, Optional, Any, List

__all__ = [
    "initialize_database",
    "get_database_stats",
    "deduplicate_images_for_exam",
    "clear_exam_results",
    "clear_exam_data",
    "clear_mismatched_results_for_quality_comparison",
    "clear_mismatched_results_with_filters",
    "reset_table",
    "update_question_fields",
    "export_total_score_diff_to_txt",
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


def update_question_fields(exam_id: str, question_id: int, fields: Dict[str, Any], 
                          json_file_path: Optional[str] = None,
                          json_fields: Optional[List[str]] = None) -> bool:
    """
    更新questions表中指定题目的字段。
    
    Args:
        exam_id: 试卷ID
        question_id: 题目ID
        fields: 要更新的字段字典，键为字段名，值为新值
                允许更新的字段：content, standard_answer, score, question_type, 
                num_blanks, explanation, crop_coordinates
        json_file_path: 可选的JSON文件路径，用于从文件中匹配题目内容
        json_fields: 可选的字段列表，指定从JSON中提取哪些字段。如果为None，则提取所有可用字段
                
    Returns:
        bool: 更新是否成功
        
    Raises:
        ValueError: 当尝试更新不允许的字段时
        Exception: 数据库操作失败时
    """
    # 定义允许更新的字段
    allowed_fields = {
        'content', 'standard_answer', 'score', 'question_type', 
        'num_blanks', 'explanation', 'crop_coordinates'
    }
    
    # 检查是否有不允许的字段
    invalid_fields = set(fields.keys()) - allowed_fields
    if invalid_fields:
        raise ValueError(f"不允许更新以下字段: {invalid_fields}. 允许更新的字段: {allowed_fields}")
    
    # 如果提供了JSON文件路径，从文件中匹配题目内容
    if json_file_path:
        import json
        import os
        
        if not os.path.exists(json_file_path):
            raise FileNotFoundError(f"JSON文件不存在: {json_file_path}")
        
        try:
            with open(json_file_path, 'r', encoding='utf-8') as f:
                json_data = json.load(f)
            
            # 从JSON中查找匹配的题目
            json_exam_id = json_data.get('id')
            if str(json_exam_id) != str(exam_id):
                logger.warning(f"JSON文件中的exam_id ({json_exam_id}) 与指定的exam_id ({exam_id}) 不匹配")
            
            # 在questions列表中查找匹配的question_id
            questions = json_data.get('questions', [])
            matched_question = None
            for q in questions:
                if q.get('id') == question_id:
                    matched_question = q
                    break
            
            if not matched_question:
                raise ValueError(f"在JSON文件中未找到question_id为{question_id}的题目")
            
            # 从JSON中提取字段值，根据json_fields参数选择性提取
            extracted_json_fields = {}
            
            # 确定要提取的字段列表
            fields_to_extract = json_fields if json_fields is not None else allowed_fields
            
            # 验证json_fields中的字段都是允许的
            if json_fields is not None:
                invalid_json_fields = set(json_fields) - allowed_fields
                if invalid_json_fields:
                    raise ValueError(f"json_fields中包含不允许的字段: {invalid_json_fields}. 允许的字段: {allowed_fields}")
            
            # 从JSON中提取指定的字段
            for field in fields_to_extract:
                if field in matched_question:
                    extracted_json_fields[field] = matched_question[field]
            
            # 合并命令行提供的字段和JSON中的字段，命令行优先
            fields = {**extracted_json_fields, **fields}
            logger.info(f"从JSON文件匹配到题目，提取字段: {list(extracted_json_fields.keys())}")
            if json_fields is not None:
                logger.info(f"指定提取字段: {json_fields}")
            else:
                logger.info("提取所有可用字段")
            
        except json.JSONDecodeError as e:
            raise ValueError(f"JSON文件格式错误: {e}")
        except Exception as e:
            raise Exception(f"读取JSON文件失败: {e}")
    
    if not fields:
        logger.warning("没有提供要更新的字段")
        return False
    
    db = _get_db()
    try:
        # 首先检查题目是否存在
        cursor = db.conn.cursor()
        cursor.execute(
            "SELECT id FROM questions WHERE exam_id = ? AND question_id = ?",
            (exam_id, question_id)
        )
        if not cursor.fetchone():
            logger.error(f"题目不存在: exam_id={exam_id}, question_id={question_id}")
            return False
        
        # 构建更新SQL语句
        set_clauses = []
        values = []
        
        for field, value in fields.items():
            set_clauses.append(f"{field} = ?")
            # 如果是crop_coordinates且为字典，转换为JSON字符串
            if field == 'crop_coordinates' and isinstance(value, dict):
                import json
                value = json.dumps(value)
            values.append(value)
        
        # 添加WHERE条件的参数
        values.extend([exam_id, question_id])
        
        sql = f"""
            UPDATE questions 
            SET {', '.join(set_clauses)}
            WHERE exam_id = ? AND question_id = ?
        """
        
        cursor.execute(sql, values)
        db.conn.commit()
        
        if cursor.rowcount > 0:
            logger.info(f"成功更新题目字段: exam_id={exam_id}, question_id={question_id}, fields={list(fields.keys())}")
            return True
        else:
            logger.warning(f"没有更新任何记录: exam_id={exam_id}, question_id={question_id}")
            return False
            
    except Exception as e:
        db.conn.rollback()
        logger.error(f"更新题目字段失败: {e}")
        raise
    finally:
        db.close()


def update_questions_from_json(json_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    从JSON数据批量更新题目字段。
    
    Args:
        json_data: 包含试卷信息的JSON数据，格式应包含id和questions字段
        
    Returns:
        List[Dict[str, Any]]: 更新结果列表，每个元素包含question_id和success状态
        
    Raises:
        ValueError: JSON格式不正确时
        Exception: 数据库操作失败时
    """
    if 'id' not in json_data or 'questions' not in json_data:
        raise ValueError("JSON数据必须包含'id'和'questions'字段")
    
    exam_id = json_data['id']
    questions = json_data['questions']
    
    if not isinstance(questions, list):
        raise ValueError("'questions'字段必须是列表")
    
    results = []
    
    for question in questions:
        if not isinstance(question, dict) or 'id' not in question:
            logger.warning(f"跳过无效的题目数据: {question}")
            continue
            
        question_id = question['id']
        
        # 提取要更新的字段（排除id）
        fields = {k: v for k, v in question.items() if k != 'id'}
        
        try:
            success = update_question_fields(exam_id, question_id, fields)
            results.append({
                'question_id': question_id,
                'success': success,
                'updated_fields': list(fields.keys())
            })
        except Exception as e:
            logger.error(f"更新题目 {question_id} 失败: {e}")
            results.append({
                'question_id': question_id,
                'success': False,
                'error': str(e)
            })
    
    return results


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


def clear_results_by_question_and_score(
    exam_id: str,
    question_id: int,
    score: float,
    clear_recognition: bool = False,
) -> int:
    """
    按题号+分数批量清理 results 表中的评分与评语，可选同时清除识别内容。
    仅影响满足 exam_id、question_id、score 完全匹配的记录。

    Args:
        exam_id (str): 考试ID
        question_id (int): 题目ID
        score (float): 需要清理的具体分数
        clear_recognition (bool): 是否同时清除识别内容（recognized_text）
    Returns:
        int: 受影响的记录数
    """
    db = _get_db()
    try:
        with db.conn:
            if clear_recognition:
                sql = (
                    "UPDATE results SET recognized_text = NULL, score = NULL, grader_comment = NULL "
                    "WHERE exam_id = ? AND question_id = ? AND score = ?"
                )
            else:
                sql = (
                    "UPDATE results SET score = NULL, grader_comment = NULL "
                    "WHERE exam_id = ? AND question_id = ? AND score = ?"
                )
            cursor = db.conn.execute(sql, (exam_id, question_id, score))
            affected = cursor.rowcount
            logger.info(
                f"按题号+分数清理: exam_id={exam_id}, question_id={question_id}, score={score}, clear_recognition={clear_recognition}, 受影响: {affected}"
            )
            return affected
    except Exception as e:
        logger.error(f"按题号+分数清理失败: {e}", exc_info=True)
        return 0
    finally:
        db.close()

def clear_mismatched_results_with_filters(
    exam_id: str, 
    question_id: Optional[int] = None,
    compare_flag: Optional[int] = None,
    clear_recognition: bool = False,
    custom_threshold: Optional[float] = None
) -> int:
    """
    根据筛选条件清空不一致的数据，以便重新识别和阅卷。
    
    Args:
        exam_id (str): 考试ID
        question_id (Optional[int]): 题号筛选
        compare_flag (Optional[int]): 比对结果筛选 
        clear_recognition (bool): 是否同时清除识别内容
        custom_threshold (Optional[float]): 自定义阈值
    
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
            _, item_thresholds = calculate_dynamic_thresholds(questions, custom_threshold=custom_threshold)
            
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
                
                # 计算比对结果 - 与stats_repo.py中的统计逻辑保持一致
                # 获取该题的总分用于计算高质量阈值
                question_score = 1.0  # 默认题目总分
                for q in questions:
                    if q.id == current_question_id:
                        question_score = float(q.score)
                        break
                
                high_quality_threshold = 6
                
                # 按优先级顺序判断compare_flag
                if ai == 0 and manual > 0 and manual <= 3:
                    current_compare_flag = 5  # 奖励分
                elif manual == 0 and ai > 0 and ai <= 3:
                    current_compare_flag = 5  # 奖励分（AI小额≤3，人工为0）
                elif diff == 0:
                    current_compare_flag = 1  # 完全一致
                elif diff <= 3:
                    current_compare_flag = 2  # 阈值内
                elif manual > 0 and ai > 0 and diff > 3 and diff <= high_quality_threshold:
                    current_compare_flag = 4  # 高质量
                elif manual == 0 and ai > 0:
                    current_compare_flag = 3  # AI有分人工无分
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
                    # 未传 compare_flag 时：清理所有筛选到的记录（0-3 全部清理）
                    # 传了 compare_flag 时：由于上方筛选已限定，此处同样加入清理集合
                    # 同时仅在不一致/异常时累加 mismatch_count 以便日志统计
                    if current_compare_flag in (0, 3):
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
            
            logger.info(f"成功清空 {affected_count} 条记录")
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


# ==================== 导出功能 ====================

def export_exam_scores_to_csv(exam_id: str, output_csv_path: str) -> Dict[str, Any]:
    """
    导出指定考试的主观题成绩为 CSV。
    输出列: ksh, zgtzf, T13-15, t13_1, t14_1, t15_1, T16, t16_1, T17, t17_1, T18, t18_1。
    
    计算规则:
    - T13-15 = t13_1 + t14_1 + t15_1
    - T16 = t16_1
    - T17 = t17_1
    - T18 = t18_1
    - zgtzf = T13-15 + T16 + T17 + T18
    
    数据来源:
    - ksh: students.secret_code
    - zgtzf 与 t13_1..t18_1: 由 results.score 计算
    - qk: manual_students.absent（缺考标记，0或1）
    
    异常与缺失处理:
    - 若某题 score 为 NULL 或不存在，则按 0 处理
    - 写入 UTF-8 编码，包含表头行
    
    Returns:
    - 统计信息字典: {"exported": 行数, "missing_score_rows": 缺分学生数}
    """
    import csv
    from pathlib import Path

    logger.info(f"开始导出考试 {exam_id} 的主观题成绩到 CSV: {output_csv_path}")
    db = _get_db()
    try:
        with db.conn:
            # 1) 查询学生基本信息
            students_rows = db.conn.execute(
                "SELECT id, secret_code, COALESCE(total_score, 0) FROM students WHERE exam_id = ? ORDER BY id",
                (exam_id,)
            ).fetchall()
            if not students_rows:
                logger.warning(f"考试 {exam_id} 没有学生数据，导出终止。")
                # 仍然写空文件但仅有表头
                header = [
                    "ksh", "zgtzf", "T13-15", "t13_1", "t14_1", "t15_1",
                    "T16", "t16_1", "T17", "t17_1", "T18", "t18_1", "qk"
                ]
                out_path = Path(output_csv_path)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                with open(out_path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(header)
                return {"exported": 0, "missing_score_rows": 0}

            # 2) 查询人工缺考标记 absent（0/1），按 exam_id + secret_code 构建映射
            ms_rows = db.conn.execute(
                """
                SELECT secret_code, COALESCE(absent, 0)
                FROM manual_students
                WHERE exam_id = ?
                """,
                (exam_id,)
            ).fetchall()
            manual_absent_map: Dict[str, int] = {str(sc): int(absent or 0) for sc, absent in ms_rows}

            # 3) 查询主观题分数（13~18）
            result_rows = db.conn.execute(
                """
                SELECT s.secret_code, r.question_id, r.score
                FROM results r
                JOIN students s ON r.exam_id = s.exam_id AND r.student_id = s.id
                WHERE r.exam_id = ? AND r.question_id IN (13, 14, 15, 16, 17, 18)
                """,
                (exam_id,)
            ).fetchall()

            # 构建分数映射: secret_code -> {qid: score}
            scores_map: Dict[str, Dict[int, float]] = {}
            for scode, qid, score in result_rows:
                if scode not in scores_map:
                    scores_map[scode] = {}
                if score is not None:
                    scores_map[scode][int(qid)] = float(score)

            # 3.5) 不依赖 mh，按考生号升序排序
            students_sorted = sorted(
                students_rows,
                key=lambda row: row[1],
            )

            # 4) 输出 CSV
            header = [
                "ksh", "zgtzf", "T13-15", "t13_1", "t14_1", "t15_1",
                "T16", "t16_1", "T17", "t17_1", "T18", "t18_1", "qk"
            ]
            out_path = Path(output_csv_path)
            out_path.parent.mkdir(parents=True, exist_ok=True)

            missing_score_rows = 0
            with open(out_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(header)
                for sid, secret_code, student_total in students_sorted:
                    ksh = str(secret_code or "").strip().zfill(10)

                    sm = scores_map.get(secret_code) or {}
                    t13 = float(sm.get(13, 0) or 0)
                    t14 = float(sm.get(14, 0) or 0)
                    t15 = float(sm.get(15, 0) or 0)
                    t16 = float(sm.get(16, 0) or 0)
                    t17 = float(sm.get(17, 0) or 0)
                    t18 = float(sm.get(18, 0) or 0)

                    # 缺考标记 qk：manual_students.absent，默认0
                    qk = int(manual_absent_map.get(secret_code, 0))

                    T13_15 = t13 + t14 + t15
                    T16 = t16
                    T17 = t17
                    T18 = t18
                    zgtzf = T13_15 + T16 + T17 + T18

                    # 缺失分数统计（任一主观题缺失）
                    if not sm or any(q not in sm for q in (13, 14, 15, 16, 17, 18)):
                        missing_score_rows += 1

                    writer.writerow([
                        ksh,  # ksh (10位，左侧补0)
                        round(zgtzf, 2),
                        round(T13_15, 2),
                        round(t13, 2),
                        round(t14, 2),
                        round(t15, 2),
                        round(T16, 2),
                        round(t16, 2),
                        round(T17, 2),
                        round(t17, 2),
                        round(T18, 2),
                        round(t18, 2),
                        qk,
                    ])

            logger.info(f"CSV 导出完成: {out_path}，学生数={len(students_rows)}，缺失分数行={missing_score_rows}")
            return {"exported": len(students_rows), "missing_score_rows": missing_score_rows}

    except Exception as e:
        logger.error(f"导出考试 {exam_id} 成绩失败: {e}", exc_info=True)
        raise
    finally:
        db.close()


# ==================== 内部辅助函数 ====================

def _get_db() -> DatabaseManager:
    return DatabaseManager(DB_PATH)


def export_total_score_diff_to_txt(exam_id: str, output_txt_path: str) -> Dict[str, int]:
    """
    导出 manual_students 与 students 表在同一 exam_id 下、按 secret_code 对齐的总分分差到 TXT。
    输出格式：每行两个字段，以空格分隔：
    1) students.id
    2) 分差 (manual_total_score - ai_total_score)，保留两位小数

    Args:
        exam_id: 考试ID
        output_txt_path: 输出txt文件路径

    Returns:
        统计信息字典: {"exported": 行数, "missing_manual": 没有人工总分的学生数}
    """
    logger.info(f"开始导出考试 {exam_id} 的人工-AI总分分差到 TXT: {output_txt_path}")
    db = _get_db()
    try:
        with db.conn:
            rows = db.conn.execute(
                """
                SELECT 
                    s.id AS student_id,
                    COALESCE(ms.total_score, 0) AS manual_score,
                    COALESCE(s.total_score, 0) AS ai_score
                FROM students s
                LEFT JOIN manual_students ms 
                    ON s.exam_id = ms.exam_id AND s.secret_code = ms.secret_code
                WHERE s.exam_id = ?
                """,
                (exam_id,)
            ).fetchall()

            diffs: List[tuple] = []
            missing_manual = 0
            for sid, manual_score, ai_score in rows:
                if manual_score is None:
                    missing_manual += 1
                    manual_score = 0.0
                if ai_score is None:
                    ai_score = 0.0
                diff = float(manual_score) - float(ai_score)
                diffs.append((sid, diff))

            # 分差从高到低排序
            diffs.sort(key=lambda x: x[1], reverse=True)

            from pathlib import Path
            out_path = Path(output_txt_path)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as f:
                for sid, diff in diffs:
                    f.write(f"{sid} {diff:.2f}\n")

            logger.info(f"分差TXT导出完成: {out_path}，学生数={len(rows)}，缺人工总分={missing_manual}")
            return {"exported": len(rows), "missing_manual": missing_manual}
    except Exception as e:
        logger.error(f"导出考试 {exam_id} 分差失败: {e}", exc_info=True)
        raise
    finally:
        db.close()