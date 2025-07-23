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
                return "Accurately extract all handwritten text from the image. All mathematical formulas, numbers, and symbols must be returned in LaTeX format.Don't hallucinate to extract the content that does not exist in the image."
            else:  # fill_blank
                # 为填空题保留精确的、要求LaTeX的提示
                return "Accurately extract all handwritten text. All mathematical formulas and symbols must be returned in LaTeX format.Numbers must be returned directly.Don't hallucinate to extract the content that does not exist in the image."
        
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
        prompt_header = f"""你是一名专业且严谨的阅卷教师，你的任务是根据提供的材料对学生答案进行评分。

【重要规则】如果学生答案为空、仅包含空格、或明显未作答（如“无”、“不会”、“未答”），必须给0分，并在rationale中说明“未作答”或“答案为空”。如果识别内容开头有18.等数字字样，则代表这是题号，不涉及评分。

**题目内容：**
{question.content}

**学生答案：**
"{student_answer}"

**满分：**
{question.score} 分
"""

        # 添加特定类型字段和说明
        if question.question_type == 'subjective':
            prompt_body = f"""
**标准答案：**
{question.standard_answer}

**评分标准/说明（如有）：**
{question.explanation or '无'}

**主观题评分说明：**
请严格按照以下步骤进行评分：

0.  检查学生是否作答：如果学生答案为空、仅包含空格、或明显未作答（如“无”、“不会”、“未答”），直接给0分，并在rationale中说明“未作答”或“答案为空”。

1.  分析学生答案：首先，认真理解学生的作答内容，在你的思考过程中复述其核心观点或结论。

2.  分析标准答案：明确标准答案要求的关键知识点、公式或结论。

3.  等价性判断与评分：
    * 重点判断学生答案是否在数学或逻辑上与标准答案等价，即使表达形式不同也要考虑等价性。例如，y = (e - 1)x - 1 与 y = ex - x - 1 是等价的。
    * 对比学生的推理过程和结果与标准答案的关键点。
    * 根据正确程度和覆盖关键点的多少，酌情给分。
    * 如果过程正确但结果错误，可酌情给分。
    * 如果答案正确但过程错误，只给答案分数，不允许给全部分数。
    * 如果学生答案根本错误或无关，给0分。
    * 如果学生答案写的很多，即使完全无关或错误，可给1分。

4.  输出格式：根据你的分析，给出最终得分和评分理由。评分理由（rationale）必须为中文。

"""
        else:  # 默认为填空题
            prompt_body = f"""
**标准答案：**
{question.standard_answer}

**填空题评分说明：**
1. 你的任务是严格判断“学生答案”与“标准答案”是否一致。
2. 学生答案应与标准答案完全一致或仅有微小差异。
3. 如果本题有多个空（共{question.num_blanks}空），请按比例给分——每个空答对得{question.score / question.num_blanks:.2f}分。
4. 评分理由（rationale）必须为中文。
"""

        # 为所有提示添加最终的JSON输出格式说明
        prompt_footer = """
**必须输出如下JSON格式，仅输出JSON，不要输出其他文本、解释或致歉。**
```json
{
    "score": <数值分数>,
    "rationale": "<详细中文评分理由>"
}
```
"""
        return prompt_header + prompt_body + prompt_footer 