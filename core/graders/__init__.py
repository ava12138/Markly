"""
智能阅卷器工厂
根据指定的模式返回一个具体的阅卷器实例。
"""
import logging
from typing import Dict
from .base import BaseGrader
from .api_grader import APIGrader
from .local_grader import LocalGrader
from .curl_grader import CurlGrader

logger = logging.getLogger(__name__)

# 在这里可以添加更多阅卷器
GRADER_MAP = {
    "api": APIGrader,
    "local": LocalGrader,
    "curl": CurlGrader,
}

# 全局阅卷器缓存，避免重复创建实例
_grader_cache: Dict[str, BaseGrader] = {}

def get_grader(mode: str = "api", **kwargs) -> BaseGrader:
    """
    获取一个智能阅卷器的实例（带缓存机制）。

    Args:
        mode (str): 阅卷器模式，例如 "api", "local", "curl"。默认为 "api"。
        **kwargs: 传递给阅卷器构造函数的额外参数。

    Returns:
        BaseGrader: 一个具体的阅卷器实例。

    Raises:
        ValueError: 如果请求的模式不存在。
    """
    grader_class = GRADER_MAP.get(mode)
    if not grader_class:
        raise ValueError(f"未知的阅卷器模式: '{mode}'. 可用模式: {list(GRADER_MAP.keys())}")
    
    # 生成缓存键，包含模式和关键参数
    cache_key = f"{mode}_{hash(str(sorted(kwargs.items())))}"
    
    # 检查缓存
    if cache_key in _grader_cache:
        logger.info(f"使用缓存的阅卷器: {mode}")
        return _grader_cache[cache_key]
    
    # 创建新实例并缓存
    logger.info(f"创建新的阅卷器: {mode}")
    grader = grader_class(**kwargs)
    _grader_cache[cache_key] = grader
    
    return grader

def clear_grader_cache():
    """清空阅卷器缓存（用于测试或重置）"""
    global _grader_cache
    logger.info("清空阅卷器缓存")
    _grader_cache.clear() 