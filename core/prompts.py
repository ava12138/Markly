# xm/core/prompts.py

class OcrPrompts:
    """
    管理并提供基于识别器类型和问题类型的OCR提示。
    """
    
    @staticmethod
    def get_prompt(recognizer_type: str, question_type: str) -> str:
        """
        获取适当的OCR提示。

        Args:
            recognizer_type (str): 识别器的类型 ('local' 或 'api').
            question_type (str): 问题的类型 ('subjective' 或 'fill_blank').

        Returns:
            str: 生成的提示。
        """
        # 对本地模型和API模型使用相同的、经过优化的提示逻辑
        if 'local' in recognizer_type or 'api' in recognizer_type or 'vllm' in recognizer_type:
            if question_type == 'subjective':
                # 为主观题提供一个更通用的文本提取提示
                return "This is a subjective answer. Accurately extract all handwritten text from the image. All mathematical formulas, numbers, and symbols must be returned in LaTeX format."
            else:  # fill_blank
                # 为填空题保留精确的、要求LaTeX的提示
                return "This is a fill-in-the-blank answer. Accurately extract all handwritten text. All mathematical formulas, numbers, and symbols must be returned in LaTeX format."
        
        else:
            # 默认后备提示
            return "Extract all text from the image."


class GraderPrompts:
    """
    管理并提供评分提示。
    """

    @staticmethod
    def get_prompt(question, student_answer: str) -> str:
        """
        使用思维链方法构建结构化的评分提示。
        """
        # 基础提示结构
        prompt_header = f"""You are a professional and rigorous grading teacher. Your task is to grade the student's answer based on the provided materials.

**Question:**
{question.content}

**Student's Answer:**
"{student_answer}"

**Maximum Score:**
{question.score} points
"""

        # 添加特定类型字段和说明
        if question.question_type == 'subjective':
            prompt_body = f"""
**Standard Answer:**
{question.standard_answer}

**Grading Criteria/Explanation (if any):**
{question.explanation or 'N/A'}

**Instructions for Subjective Question Grading:**
Follow these steps to grade the answer:

1.  **Analyze Student's Answer:** First, carefully understand the student's response. Re-state their core argument or result in your internal thought process.

2.  **Analyze Standard Answer:** Identify the key concepts, formulas, or conclusions required by the standard answer.

3.  **Perform Equivalence Check & Scoring:**
    *   **Crucially, determine if the student's answer is mathematically or logically equivalent to the standard answer, even if the form is different.** For example, `y = (e - 1)x - 1` is equivalent to `y = ex - x - 1`.
    *   Compare the student's reasoning and results against the key points of the standard answer.
    *   Award partial credit based on the degree of correctness and coverage of key points.
    *   If the student's answer is fundamentally incorrect or irrelevant, award 0 points.

4.  **Format Output:** Based on your analysis, provide the final score and rationale. The "rationale" MUST be in Chinese.

"""
        else:  # 默认为填空题
            prompt_body = f"""
**Standard Answer:**
{question.standard_answer}

  **Instructions for Fill-in-the-Blank Grading:**
  1.  Your task is to strictly determine if the "Student's Answer" is correct compared to the "Standard Answer".
  2.  The student's answer should be an exact match or a trivial variation of the standard answer.
  3.  If this question has multiple blanks ({question.num_blanks} blank(s)), award points proportionally - each correct blank gets {question.score / question.num_blanks:.2f} points.
  4.  The "rationale" MUST be in Chinese.
"""

        # 为所有提示添加最终的JSON输出格式说明
        prompt_footer = """
**Required JSON Output Format:**
Respond in JSON format ONLY, inside a ```json ... ``` block. Do not output any other text, explanations, or apologies.
{
    "score": <numerical_score>,
    "rationale": "<detailed_explanation_in_chinese>"
}
"""
        return prompt_header + prompt_body + prompt_footer 