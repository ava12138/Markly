"""
OCR识别器工厂
根据指定的模式返回一个具体的OCR识别器实例。
"""
import logging
from typing import  Optional
from .base import BaseOCRRecognizer
from .providers import LocalRecognizer, CloudAPIRecognizer, FastAPIRemoteRecognizer
from PIL import Image
from core.prompts import OcrPrompts

logger = logging.getLogger(__name__)

# OCR识别器映射表
RECOGNIZER_MAP = {
    "local": LocalRecognizer,        # 本地服务（进程隔离）
    "api": CloudAPIRecognizer,       # 云端API（阿里云等）
    "remote": FastAPIRemoteRecognizer,  # GPU FastAPI 服务
}

# 默认提示词（针对试卷文字优化）
_DEFAULT_PROMPT = (
    "This image contains printed text, likely from an exam paper.\n"
    "Please recognize all text content, ensuring each line is captured.\n"
    "The content may include Chinese text, mathematical formulas, numbers, and symbols.\n"
    "All mathematical content should be returned in LaTeX format for accuracy."
)

# 对外暴露
__all__ = [
    "RECOGNIZER_MAP",
    "perform_ocr",
] 

def _get_recognizer(mode: str = "local", **kwargs) -> BaseOCRRecognizer:
    """
    获取一个OCR识别器的实例（带缓存机制）。
    优先使用SessionManager的session state缓存，确保跨页面模型复用。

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
    
    # 优先使用SessionManager的缓存（确保跨页面持久化）
    try:
        from utils.session_manager import SessionManager
        return SessionManager.get_cached_recognizer(mode, **kwargs)
    except ImportError:
        # 如果不在Streamlit环境中，直接创建实例
        logger.warning("不在Streamlit环境中，直接创建识别器实例")
        return recognizer_class(**kwargs)

def perform_ocr(
    image: Image.Image,
    mode: str,
    *,
    question_type: Optional[str] = None,
    prompt: Optional[str] = None,
) -> str:
    """统一的 OCR 识别入口函数

    该函数仅负责调用底层识别器并返回结果，避免 UI 层与 ``get_recognizer`` 直接耦合。

    Args:
        image: 待识别的 :class:`PIL.Image.Image` 对象。
        mode: OCR 识别器模式（"local" / "api" / "vllm" 等）。
        question_type: 题目类型，用于从 OcrPrompts 获取提示词。
        prompt: 自定义提示词，若为 ``None`` 则使用默认提示词。

    Returns:
        str: 识别到的文本内容，如无文本则返回固定中文提示。
    """
    if prompt is None:
        # 若提供 question_type，则优先从 OcrPrompts 获取
        if question_type in {"subjective", "fill_blank"}:
            prompt = OcrPrompts.get_prompt(mode, question_type)
        else:
            prompt = _DEFAULT_PROMPT

    try:
        recognizer = _get_recognizer(mode)
        result = recognizer.recognize(image, prompt)
        return result or "无法从图像中提取任何文字。"
    except Exception as exc:
        logger.error("OCR执行失败: %s", exc, exc_info=True)
        raise

