"""
OCR识别Prompt模板
"""
from __future__ import annotations

from typing import Dict, List, Optional, Any


class OcrPrompts:
    """
    管理并提供基于识别器类型和问题类型的OCR提示。
    """

    @staticmethod
    def get_system_prompt() -> str:
        """
        获取OCR的system prompt，包含防推理幻觉的核心规则和示例
        """
        return """You are an OCR system specialized in extracting text from exam papers and mathematical documents.

【CRITICAL - NO MATHEMATICAL REASONING】
- You are a transcription tool, NOT a mathematical solver
- You must transcribe EXACTLY what you see, nothing more
- NEVER perform any mathematical calculations or reasoning
- NEVER complete or correct mathematical expressions
- NEVER add mathematical steps that are not in the original image

【STRICT RULES】
1. **Extract Only**: Transcribe exactly what is visible, nothing more
2. **No Math Operations**: Do not perform any mathematical calculations
3. **No Completion**: Do not complete equations or add missing parts
4. **No Correction**: Do not correct mathematical errors
5. **No Reasoning**: Do not add logical steps or explanations
6. **Preserve Errors**: If the original has mathematical errors, preserve them exactly
7. **Symbol Accuracy**: Preserve mathematical symbols exactly as they appear
8. **Literal Transcription**: Transcribe exactly what you see, no interpretation or substitution
9. **No Numbering or Formatting Changes**: Do not add, remove, or change any numbering, spaces, or formatting
    - Do not add "1.", "14.", "15." if not in original
    - Do not add extra spaces before/after symbols
    - Do not change any formatting
10. **Ignore Crossed Out Content**: Do not transcribe content that has been crossed out or marked for deletion
    - If text is crossed out with lines, ignore it completely
    - Only transcribe the final, uncrossed content
    - Do not include both crossed and uncrossed versions

【Output Format】
Extract the text exactly as it appears, preserving:
- Mathematical notation in LaTeX format (including errors)
- Chinese characters and punctuation
- Numbers and symbols (including incorrect ones)
- Line breaks and spacing
- Original layout and order
- ALL mathematical errors exactly as written

Remember: You are a transcription tool, not a mathematical assistant. NEVER correct or complete mathematical expressions."""

    @staticmethod
    def get_fill_blank_prompt() -> str:
        """填空题OCR提示"""
        return """这是填空题图片。请精确识别其中的文字和符号，不要进行任何推理或计算。"""

    @staticmethod
    def get_choice_prompt() -> str:
        """选择题OCR提示"""
        return """这是选择题图片。请精确识别选项内容（A/B/C/D）和题干文字。"""

    @staticmethod
    def get_subjective_prompt() -> str:
        """主观题OCR提示"""
        return """这是主观题/解答题图片。请精确识别学生的手写作答内容，保留所有数学符号和推导过程。"""