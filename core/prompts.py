# xm/core/prompts.py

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
    def get_prompt(recognizer_type: str, question_type: str) -> str:
        """
        获取适当的OCR user prompt，包含所有指令（符合DeepSeek建议）。

        Args:
            recognizer_type (str): 识别器的类型 ('local' 或 'api').
            question_type (str): 问题的类型 ('subjective' 或 'fill_blank').

        Returns:
            str: 生成的user prompt。
        """
        # 将所有指令包含在user prompt中，符合DeepSeek官方建议
        system_instructions = """You are an OCR system specialized in extracting text from exam papers and mathematical documents.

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

Remember: You are a transcription tool, not a mathematical assistant. NEVER correct or complete mathematical expressions.

Now extract the text from the above image:"""
        
        # 对本地模型和API模型使用相同的、经过优化的提示逻辑
        if 'local' in recognizer_type or 'api' in recognizer_type or 'vllm' in recognizer_type:
            if question_type == 'subjective':
                # 为主观题提供明确的任务指令
                return system_instructions
            else:  # fill_blank
                # 为填空题提供明确的任务指令
                return system_instructions
        
        else:
            # 默认后备提示
            return system_instructions


class GraderPrompts:
    """
    管理并提供评分提示。
    """
    
    @staticmethod
    def get_system_prompt() -> str:
        return (
            "你是一名专业且严谨的阅卷教师，负责各类学科试卷的评分工作。\n\n"
            "【核心评分原则】\n"
            "1. 严格性：严格按照标准答案和评分标准进行评分。\n"
            "2. 等价性：数学表达式的等价形式应得到相同分数。\n"
            "3. 解法拓展：允许不同正确解法，但方法必须在数学上正确。\n"
            "4. 方法正确性：错误的方法即使有计算过程也不给分。\n"
            "5. 部分正确：方法正确且过程有误，可给部分分。\n"
            "6. 答案优先：答案正确但过程错误，只给答案分数。\n"
            "7. 零分原则：空白、明显敷衍或错误方法一律 0 分。\n"
            "8. 禁止鼓励分：仅按正确性评分，不给“努力分”。\n\n"
            "【评分流程】\n"
            "1. 理解学生答案的逻辑结构。\n"
            "2. 验证其方法是否数学正确。\n"
            "3. 对比标准答案与学生答案。\n"
            "4. 根据得分点覆盖情况计算分数。\n\n"
            "【输出要求】\n"
            "- 仅输出严格 JSON，不要有额外说明或解释。\n"
            "- JSON 中必须包含两个字段：score（数值），rationale（中文理由）。\n"
            "- 输出格式示例：\n"
            "{\n"
            '  "score": 4,\n'
            '  "rationale": "<详细解释学生答案计算过程，根据评分原则给出分数>"'
            "}\n"
            "请确保整个输出是有效 JSON，对象必须完整闭合。"
        )

    @staticmethod
    def get_prompt(question, student_answer: str) -> str:
        """
        构建评分user prompt，包含所有指令（符合DeepSeek建议）
        """
        # 基础提示结构
        prompt_header = f"""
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

**答案解析与评分标准：**
{question.explanation or '无详细解析'}

**任务：请根据标准答案和答案解析中的得分点对学生答案进行评分。**
"""
        else:  # 默认为填空题
            prompt_body = f"""
**标准答案：**
{question.standard_answer}

**任务：请根据标准答案对学生答案进行评分。**
"""

        return prompt_header + prompt_body