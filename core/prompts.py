"""
Prompt模板管理

所有Agent使用的Prompt模板集中管理
"""
from .ocr_prompts import OcrPrompts
from .grading_prompts import GradingPrompts

__all__ = ["OcrPrompts", "GradingPrompts"]