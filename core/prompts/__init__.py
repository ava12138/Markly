"""
Prompt模板包

集中管理所有Agent使用的Prompt模板
"""
from .ocr_prompts import OcrPrompts
from .grading_prompts import GraderPrompts, PRMGraderPrompts, QAAgentPrompts, SolutionExplorerPrompts, RouterAgentPrompts

GradingPrompts = GraderPrompts

__all__ = ["OcrPrompts", "GraderPrompts", "PRMGraderPrompts", "QAAgentPrompts", "SolutionExplorerPrompts", "RouterAgentPrompts", "GradingPrompts"]