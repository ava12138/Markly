"""
OCR识别器工厂
根据指定的模式返回一个具体的OCR识别器实例。
"""
from .base import BaseOCRRecognizer
from .local.recognizer import LocalRecognizer
from .api_ocr import APIRecognizer

# 在这里可以添加更多识别器
RECOGNIZER_MAP = {
    "local": LocalRecognizer,
    "api": APIRecognizer,
}

def get_recognizer(mode: str = "local", **kwargs) -> BaseOCRRecognizer:
    """
    获取一个OCR识别器的实例。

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
    
    return recognizer_class(**kwargs) 