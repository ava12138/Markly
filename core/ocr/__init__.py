"""
OCR识别器工厂
根据指定的模式返回一个具体的OCR识别器实例。
"""
import asyncio
import logging
import os
from typing import  Optional, List
from .base import BaseOCRRecognizer
from PIL import Image
from core.prompts import OcrPrompts
from core.ocr.postprocess import postprocess_ocr

logger = logging.getLogger(__name__)

# OCR识别器映射表 - 动态构建，支持无GPU环境
RECOGNIZER_MAP = {}

# 检查是否启用本地GPU模式
enable_local_gpu = os.getenv("ENABLE_LOCAL_GPU", "true").lower() == "true"

# 尝试导入各种识别器，失败时优雅跳过
try:
    from .providers import CloudAPIRecognizer, FastAPIRemoteRecognizer
    RECOGNIZER_MAP["api"] = CloudAPIRecognizer       # 云端API（阿里云等）
    RECOGNIZER_MAP["remote"] = FastAPIRemoteRecognizer  # GPU FastAPI 服务
except ImportError as e:
    logger.warning(f"导入API识别器失败: {e}")

# 只有在启用本地GPU时才尝试导入本地识别器
if enable_local_gpu:
    try:
        from .providers import LocalRecognizer
        RECOGNIZER_MAP["local"] = LocalRecognizer        # 本地服务（进程隔离）
    except ImportError as e:
        logger.warning(f"导入本地识别器失败（可能是GPU环境缺失）: {e}")
else:
    logger.info("本地GPU模式已禁用 (ENABLE_LOCAL_GPU=false)")

# 确保至少有一个识别器可用
if not RECOGNIZER_MAP:
    logger.error("无法导入任何OCR识别器，系统将无法正常工作")
else:
    logger.info(f"可用OCR识别器: {list(RECOGNIZER_MAP.keys())}")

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

def perform_ocr(
    image: Image.Image,
    mode: str,
    *,
    question_type: Optional[str] = None,
    prompt: Optional[str] = None,
    question_id: Optional[int] = None,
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
        logger.info(f"OCR识别结果: {result}")
        # 后处理（传入question_type）
        result = postprocess_ocr(result, question_id=question_id, question_type=question_type)
        logger.info(f"OCR后处理结果: {result}")
        return result or "无法从图像中提取任何文字。"
    except Exception as exc:
        logger.error("OCR执行失败: %s", exc, exc_info=True)
        raise


def perform_ocr_batch(
    images: List[Image.Image],
    mode: str,
    *,
    question_types: Optional[List[str]] = None,
    prompts: Optional[List[str]] = None,
    question_ids: Optional[List[int]] = None,
    task_id: str = None,
) -> List[str]:
    """批量 OCR 识别入口函数

    Args:
        images: 待识别的 :class:`PIL.Image.Image` 对象列表。
        mode: OCR 识别器模式（"local" / "api" / "vllm" 等）。
        question_types: 题目类型列表，用于从 OcrPrompts 获取提示词。
        prompts: 自定义提示词列表，若为 ``None`` 则使用默认提示词。
        question_ids: 题目ID列表。

    Returns:
        List[str]: 识别到的文本内容列表。
    """
    if not images:
        return []
    
    # 处理默认参数
    if question_types is None:
        question_types = [None] * len(images)
    if prompts is None:
        prompts = [None] * len(images)
    if question_ids is None:
        question_ids = [None] * len(images)
    
    # 确保列表长度一致
    if len(question_types) != len(images):
        question_types = [question_types[0] if question_types else None] * len(images)
    if len(prompts) != len(images):
        prompts = [prompts[0] if prompts else None] * len(images)
    if len(question_ids) != len(images):
        question_ids = [question_ids[0] if question_ids else None] * len(images)
    
    # 构建提示词列表
    final_prompts = []
    for i, (prompt, question_type) in enumerate(zip(prompts, question_types)):
        if prompt is None:
            if question_type in {"subjective", "fill_blank"}:
                prompt = OcrPrompts.get_prompt(mode, question_type)
            else:
                prompt = _DEFAULT_PROMPT
        final_prompts.append(prompt)
    
    try:
        recognizer = _get_recognizer(mode)
        
        # 检查是否支持批处理
        if hasattr(recognizer, 'recognize_batch'):
            # 尝试调用批处理，如果底层不支持task_id参数，会抛出异常
            try:
                results = recognizer.recognize_batch(images, final_prompts, task_id=task_id)
            except TypeError:
                # 如果底层不支持task_id参数，降级到单张处理
                logger.warning("底层recognize_batch不支持task_id参数，降级到单张处理")
                results = []
                for i, (image, prompt) in enumerate(zip(images, final_prompts)):
                    result = recognizer.recognize(image, prompt)
                    results.append(result)
        else:
            # 降级到单张处理
            results = []
            for i, (image, prompt) in enumerate(zip(images, final_prompts)):
                result = recognizer.recognize(image, prompt)
                results.append(result)
        
        # 后处理
        processed_results = []
        for i, (result, question_id, question_type) in enumerate(zip(results, question_ids, question_types)):
            processed_result = postprocess_ocr(result, question_id=question_id, question_type=question_type)
            processed_results.append(processed_result or "无法从图像中提取任何文字。")
        
        logger.info(f"批量OCR识别完成，共处理 {len(images)} 张图片")
        return processed_results
        
    except Exception as exc:
        logger.error("批量OCR执行失败: %s", exc, exc_info=True)
        raise



def _get_recognizer(mode: str = "remote", **kwargs) -> BaseOCRRecognizer:
    """
    获取一个OCR识别器的实例。
    这个函数现在只负责创建实例，缓存逻辑由调用方处理。

    Args:
        mode (str): 识别器模式，例如 "remote" 或 "api"。默认为 "remote"。
        **kwargs: 传递给识别器构造函数的额外参数。

    Returns:
        BaseOCRRecognizer: 一个具体的识别器实例。

    Raises:
        ValueError: 如果请求的模式不存在。
    """
    # 如果没有可用的识别器，自动回退到远程模式
    if not RECOGNIZER_MAP:
        logger.warning("本地无可用识别器，自动回退到远程模式")
        try:
            from .providers import FastAPIRemoteRecognizer
            return FastAPIRemoteRecognizer(**kwargs)
        except ImportError:
            raise RuntimeError("无法导入任何OCR识别器，请检查环境配置")
    
    recognizer_class = RECOGNIZER_MAP.get(mode)
    if not recognizer_class:
        available_modes = list(RECOGNIZER_MAP.keys())
        raise ValueError(f"未知的OCR识别器模式: '{mode}'. 可用模式: {available_modes}")
    
    # 直接创建并返回新实例
    return recognizer_class(**kwargs)