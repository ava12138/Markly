import re

def smart_latex_formatter(text: str, question_type: str) -> str:
    """
    根据题型智能格式化LaTeX内容
    
    Args:
        text: OCR识别的原始文本
        question_type: 题目类型 ('fill_blank' 或 'subjective')
    
    Returns:
        str: 格式化后的文本
    """
    if not text:
        return ""
    
    if question_type == 'fill_blank':
        # 填空题：如果是纯数学公式且没有$符号，自动添加
        if _is_pure_math_expression(text.strip()) and '$' not in text:
            return f"${text.strip()}$"
        return text
    else:
        # 主观题：保持原样，因为模型已经正确处理了$符号
        return text

def _is_pure_math_expression(text: str) -> bool:
    """
    判断是否为纯数学表达式
    """
    if not text:
        return False
    
    # 去除空白字符
    text = text.strip()
    
    # 检查是否包含LaTeX数学符号
    math_indicators = [
        '\\frac', '\\sqrt', '\\sin', '\\cos', '\\tan', '\\log', '\\ln',
        '\\alpha', '\\beta', '\\gamma', '\\theta', '\\pi', '\\Delta',
        '^', '_', '\\cdot', '\\times', '\\div', '\\pm', '\\mp',
        '\\geq', '\\leq', '\\neq', '\\approx', '\\equiv',
        '\\int', '\\sum', '\\prod', '\\lim', '\\infty'
    ]
    
    # 如果包含LaTeX命令，很可能是数学表达式
    if any(indicator in text for indicator in math_indicators):
        return True
    
    # 如果包含上下标但不是文字段落，也可能是数学表达式
    if ('^' in text or '_' in text) and len(text.split()) <= 5:
        return True
    
    # 如果只包含数字、运算符、括号、字母和简单符号，也可能是数学表达式
    math_chars = set('0123456789+-*/()[]{}=<>.,\\^_abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ')
    if all(c in math_chars or c.isspace() for c in text):
        # 必须包含运算符或特殊符号才认为是数学表达式
        if any(c in '+-*/^_\\=' for c in text):
            return True
        # 或者包含字母和数字的组合（如2x, 3y等）
        has_letter = any(c.isalpha() for c in text)
        has_digit = any(c.isdigit() for c in text)
        if has_letter and has_digit:
            return True
    
    return False

def add_latex_delimiters(text: str) -> str:
    """
    一个更健壮的函数，用于查找字符串中看起来像 LaTeX 的片段，并用单个美元符号将其包裹起来，
    以便在 Streamlit 中正确呈现。它会先对片段进行清理，然后再包裹。

    Args:
        text (str): 来自 OCR 的原始文本。

    Returns:
        str: LaTeX 片段被 $ 包裹的文本。
    """
    if not text:
        return ""

    # 使用一个能够保留分隔符的正则表达式按中文/全角标点分割字符串
    parts = re.split(r'([\u4e00-\u9fa5\u3000-\u303f\uff00-\uffef]+)', text)
    
    processed_parts = []
    for part in parts:
        # 忽略空的分割结果
        if not part:
            continue

        # 如果部分是中文字符/标点，则按原样保留
        if re.fullmatch(r'[\u4e00-\u9fa5\u3000-\u303f\uff00-\uffef]+', part):
            processed_parts.append(part)
            continue
        
        # 对于非中文部分，检查是否存在LaTeX特征
        segment = part.strip()
        has_latex_chars = ('\\' in segment or '^' in segment or '_' in segment)

        if has_latex_chars:
            # 是潜在的LaTeX，进行清理和标准化
            # 1. 移除可能已存在的不完整或错误的美元符号
            if segment.startswith('$'): segment = segment[1:]
            if segment.endswith('$'): segment = segment[:-1]
            
            # 2. 修复OCR可能产生的尾部转义斜杠错误
            if segment.endswith('\\'): segment = segment[:-1]
            
            # 3. 移除清理后可能产生的首尾空白
            segment = segment.strip()

            # 4. 用单个美元符号包裹，并确保两边有空格以便与其他文本分离
            if segment:
                processed_parts.append(f" ${segment}$ ")
        else:
            # 不是LaTeX，按原样加回去
            processed_parts.append(part)
    
    final_text = "".join(processed_parts)
    # 清理多余的空格
    return re.sub(r'\s+', ' ', final_text).strip() 