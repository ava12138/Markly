"""
智能阅卷器工厂
根据指定的模式返回一个具体的阅卷器实例。
"""
import logging
from typing import Dict, List, Tuple, NamedTuple
from .base import BaseGrader
from .api_grader import APIGrader
from .local_grader import LocalGrader
from .curl_grader import CurlGrader
from .fastapi_remote import FastAPIRemoteGrader
from schemas import Question, GradeScore

logger = logging.getLogger(__name__)

# 在这里可以添加更多阅卷器
GRADER_MAP = {
    "api": APIGrader,
    "local": LocalGrader,
    "curl": CurlGrader,
    "remote": FastAPIRemoteGrader,
}

__all__ = ["GRADER_MAP", "perform_grade"]

# 全局阅卷器缓存，避免重复创建实例
_grader_cache: Dict[str, BaseGrader] = {}

def _get_grader(mode: str = "api", **kwargs) -> BaseGrader:
    """
    获取一个阅卷器的实例（带缓存机制）。

    Args:
        mode (str): 阅卷器模式，例如 "api"、"local" 或 "curl"。
        **kwargs: 传递给阅卷器构造函数的额外参数。

    Returns:
        BaseGrader: 一个具体的阅卷器实例。

    Raises:
        ValueError: 如果请求的模式不存在。
    """
    global _grader_cache
    
    grader_class = GRADER_MAP.get(mode)
    if not grader_class:
        raise ValueError(f"未知的阅卷器模式: '{mode}'. 可用模式: {list(GRADER_MAP.keys())}")
    
    # 生成缓存键，考虑所有参数
    cache_key = f"{mode}_{hash(str(sorted(kwargs.items())))}"
    
    # 检查缓存
    if cache_key in _grader_cache:
        return _grader_cache[cache_key]
    
    # 创建新实例并缓存
    grader = grader_class(**kwargs)
    _grader_cache[cache_key] = grader
    
    return grader

def clear_grader_cache():
    """清空阅卷器缓存（用于测试或重置）"""
    global _grader_cache
    _grader_cache.clear()

def preload_local_grader(**kwargs) -> BaseGrader:
    """
    预加载本地阅卷器模型，便于服务启动后直接可用。

    与 perform_grade 使用的阅卷器工厂保持一致，实例会被缓存，重复调用不会重复加载。
    可通过环境变量配置模型：
    - GRADE_LOCAL_MODEL_NAME
    - GRADE_MAX_NEW_TOKENS
    - GRADE_CONCURRENCY
    """
    grader = _get_grader("local", **kwargs)
    logger.info("本地阅卷器已预加载完成。")
    return grader

def perform_grade(
    questions: List[Question],
    answers: List[str],
    mode: str,
    use_concurrent: bool = False,  # 新增参数，控制是否并发
    task_id: str = None,  # 新增参数，用于取消检查
    **kwargs,
) -> List[GradeScore]:
    """
    统一的智能评分入口函数。

    该函数封装了获取阅卷器和执行批量评分的逻辑，直接返回可用于数据库存储的GradeScore对象。

    Args:
        questions (List[Question]): 问题对象列表。
        answers (List[str]): 对应的学生答案列表。
        mode (str): 阅卷器模式 (e.g., "api", "remote", "local")。
        use_concurrent (bool): 是否强制使用并发批量评分（如有实现）。
        **kwargs: 传递给阅卷器构造函数的额外参数。

    Returns:
        List[GradeScore]: 包含评分结果的GradeScore对象列表。

    Raises:
        Exception: 如果评分过程中发生错误。
    """
    import time
    
    if not questions or not answers:
        logger.warning("评分列表为空，无需执行。")
        return []
    
    if len(questions) != len(answers):
        raise ValueError("问题列表和答案列表的长度必须一致。")

    # 开始计时
    start_time = time.time()
    total_questions = len(questions)
    success_count = 0
    failed_count = 0
    
    logger.info(f"开始批量评分: 共 {total_questions} 道题，使用 {mode} 模式")

    try:
        grader = _get_grader(mode, **kwargs)
        logger.info(f"使用 {mode} 模式的阅卷器开始批量评分，共 {len(questions)} 道题。")
        # 根据use_concurrent参数决定是否并发
        if use_concurrent and hasattr(grader, 'grade_batch_concurrent'):
            grading_tuples = grader.grade_batch_concurrent(questions, answers, task_id=task_id)
        elif not use_concurrent and hasattr(grader, 'grade_batch_concurrent'):
            grading_tuples = grader.grade_single(questions, answers, task_id=task_id)
        elif hasattr(grader, 'grade_batch_concurrent'):
            grading_tuples = grader.grade_batch_concurrent(questions, answers, task_id=task_id)
        else:
            grading_tuples = grader.grade_single(questions, answers, task_id=task_id)
        
        # 转换为GradeScore对象并统计成功/失败
        grade_results = []
        for question_id, score, rationale in grading_tuples:
            grade_result = GradeScore(
                question_id=question_id,
                score=score,
                grader_comment=rationale
            )
            grade_results.append(grade_result)
            
            # 统计成功/失败（如果评分理由包含错误信息则认为失败）
            if "失败" in rationale or "错误" in rationale or "异常" in rationale:
                failed_count += 1
            else:
                success_count += 1
        
        # 计算耗时并记录统计信息
        end_time = time.time()
        duration = end_time - start_time
        
        logger.info(f"批量评分完成! 总计: {total_questions} 道题, 成功: {success_count}, 失败: {failed_count}, 耗时: {duration:.2f}秒")
        return grade_results
    except Exception as e:
        # 计算耗时
        end_time = time.time()
        duration = end_time - start_time
        failed_count = total_questions
        
        logger.error(f"批量评分失败! 总计: {total_questions} 道题, 成功: 0, 失败: {failed_count}, 耗时: {duration:.2f}秒, 错误: {e}", exc_info=True)
        # 重新抛出异常，让上层调用者（如UI）能够捕获并处理
        raise