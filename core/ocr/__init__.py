"""
OCR识别器工厂
根据指定的模式返回一个具体的OCR识别器实例。
"""
import logging
from typing import Dict, Optional
from .base import BaseOCRRecognizer
from .local.recognizer import LocalRecognizer
from .api_ocr import APIRecognizer

logger = logging.getLogger(__name__)

# 在这里可以添加更多识别器
RECOGNIZER_MAP = {
    "local": LocalRecognizer,
    "api": APIRecognizer,
}

# 全局识别器缓存，避免重复创建模型实例
_recognizer_cache: Dict[str, BaseOCRRecognizer] = {}

def get_recognizer(mode: str = "local", **kwargs) -> BaseOCRRecognizer:
    """
    获取一个OCR识别器的实例（带缓存机制）。

    Args:
        mode (str): 识别器模式，例如 "local" 或 "api"。默认为 "local"。
        **kwargs: 传递给识别器构造函数的额外参数。

    Returns:
        BaseOCRRecognizer: 一个具体的识别器实例。

    Raises:
        ValueError: 如果请求的模式不存在。
    """
    recognizer_class = RECOGNIZER_MAP.get(mode)
    if not recognizer_class:
        raise ValueError(f"未知的OCR识别器模式: '{mode}'. 可用模式: {list(RECOGNIZER_MAP.keys())}")
    
    # 生成缓存键，包含模式和关键参数
    cache_key = f"{mode}_{hash(str(sorted(kwargs.items())))}"
    
    # 检查缓存
    if cache_key in _recognizer_cache:
        logger.info(f"使用缓存的OCR识别器: {mode}")
        return _recognizer_cache[cache_key]
    
    # 创建新实例并缓存
    logger.info(f"创建新的OCR识别器: {mode}")
    recognizer = recognizer_class(**kwargs)
    _recognizer_cache[cache_key] = recognizer
    
    return recognizer

def clear_recognizer_cache():
    """清空识别器缓存（用于测试或重置）"""
    global _recognizer_cache
    logger.info("清空OCR识别器缓存")
    _recognizer_cache.clear() 