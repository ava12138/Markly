import re

# 丰富的常见OCR误识别映射表，参考MobileRead OCR Villains等资料
COMMON_MISRECOGNITION = {
    # 整体符号映射（优先级最高）
    r'→': '-2',
    r'\\$\\rightarrow\\$': '-2',  # 处理LaTeX格式的箭头
    r'\\$\\rightarrow': '-2',    # 处理不完整的LaTeX箭头
    r'\\rightarrow\\$': '-2',    # 处理不完整的LaTeX箭头
    r'\\rightarrow': '-2',  # 匹配字面量的 \rightarrow
    r'\\ri9htarr0w': '-2',  # 处理g被识别为9的情况
    r'\\forall': '2',  # LaTeX for all符号
    r'\\f0ra11': '2',  # OCR误识别的 \forall
    r'\\lambda': '2',  # LaTeX lambda符号
    r'\\nabla\^2': '-2',  # LaTeX nabla squared，原本应该是-2前面画叉
    r'\\neg': '-',
    r'\\nu': '2',
    r'\\mathfrak\{a\}': '2',  # LaTeX fraktur a，应该是2
    r'\\downarrow': '2',
    r'\\nearrow': '2',  # LaTeX north east arrow，应该是2
    r'\\varpi': '2',
    r'\\ell': '2',
    r'\\varnothing': '2',
    r'γ': '2',  # 2被识别为γ
    r'√': '2',  # 2被识别为√
    r'∇': '2',
    r'∂': '2',
    r'λ': '2',
    r'乙': '2',  # 2被识别为汉字乙
    r'>=': '2',
    r'->': '-2',
    r'~': '-',
    r'–': '-',  # 长破折号
    r'—': '-',  # 超长破折号
    r'_': '-',  # 下划线
    r'\\sim': '-',  # LaTeX波浪线
    
    # 数学符号误识别
    r'\\times': 'x',
    r'×': 'x',
    r'÷': '/',
    r'\\div': '/',
    r'\\pm': '+/-',
    r'\\mp': '-/+',
    r'±': '+/-',  # Unicode正负号
    r'∓': '-/+',  # Unicode负正号
    r'\\cdot': '*',
    r'\\ast': '*',
    r'\\circ': 'o',
    r'\\bullet': '*',
    r'\\ldots': '...',
    r'\\cdots': '...',
    r'\\leq': '<=',
    r'\\geq': '>=',
    r'≤': '<=',  # Unicode小于等于
    r'≥': '>=',  # Unicode大于等于
    r'\\neq': '!=',
    r'≠': '!=',  # Unicode不等于
    r'\\approx': '~',
    r'≈': '~',  # Unicode约等于
    r'\\equiv': '==',
    r'≡': '==',  # Unicode恒等于
    r'\\infty': '∞',
    r'∞': '∞',  # Unicode无穷大

    # 数字误识别
    r'①': '1',
    r'②': '2',
    r'③': '3',
    r'④': '4',
    r'⑤': '5',
    r'⑥': '6',
    r'⑦': '7',
    r'⑧': '8',
    r'⑨': '9',

    # 单个字符误识别（优先级最低）- 只处理数学符号和特殊字符
    r'\\gamma': '2',
    r'\\mathcal\{V\}': '2',
    # 只处理明显的误识别，不破坏标准LaTeX公式
    r'\\sqrt\{\}': '2',  # 空的根号被误识别为2
    # 移除可能影响单词的单个字符映射
    # r'O': '0',  # 可能影响单词
    # r'o': '0',  # 可能影响单词
    # r'g': '9',  # 可能影响单词
    # r'l': '1',  # 可能影响单词
    # r'I': '1',  # 可能影响单词
    # r'v': '2',  # 可能影响单词
    
    # 其他清理
    r'\\quad': '',
}

def clean_crossed_out_content(text: str) -> str:
    """
    清理划掉的内容，只保留学生实际作答的部分
    处理如 $\boxed{4} - 2$ 这种情况，其中 \boxed{4} 是划掉的内容
    """
    if not text:
        return ""
    
    # 处理 \boxed{...} 后面跟着其他内容的情况
    # 如果 \boxed{...} 后面有非空白字符，则删除 \boxed{...}
    # 但要注意，如果 \boxed{...} 是唯一内容，则保留
    # 检查是否包含 \boxed{...} 后面跟着其他内容
    # 检测：如果 \boxed{...} 后面有非空白字符且不是结尾符号，则删除 \boxed{...}
    # 但如果是单独的 \boxed{...}，则保留
    if re.search(r'\\boxed\{[^}]*\}\s*[^\s\$]', text):
        # 删除 \boxed{...} 部分，保留后面的内容
        text = re.sub(r'\\boxed\{[^}]*\}\s*', '', text)
    
    # 处理被删除线标记的内容
    # 删除 \cancel{...} 或 \bcancel{...} 等删除线命令
    text = re.sub(r'\\cancel\{[^}]*\}', '', text)
    text = re.sub(r'\\bcancel\{[^}]*\}', '', text)
    text = re.sub(r'\\xcancel\{[^}]*\}', '', text)
    
    # 处理被 ~~ 包围的删除内容
    text = re.sub(r'~~([^~]*)~~', '', text)
    
    # 清理多余的空格
    text = re.sub(r'\s+', ' ', text).strip()
    
    return text

def postprocess_ocr(text: str, question_id: int = None, question_type: str = None) -> str:
    """
    对OCR识别结果进行后处理，修正常见符号和数字误识别。
    仅在填空题时做自动映射。
    """
    if not text:
        return ""
    
    
    # 先进行映射处理，再清洗题号
    if question_type == 'fill_blank':
        # 先清理划掉的内容
        text = clean_crossed_out_content(text)
        
        # 智能映射：只对数学表达式和LaTeX符号进行映射
        # 1. 先处理LaTeX命令（以\开头的）和数学符号
        # 只处理明确的误识别，避免破坏标准LaTeX公式
        latex_patterns = {k: v for k, v in COMMON_MISRECOGNITION.items() 
                         if k.startswith(r'\\') or k in ['→', '×', '÷', '±', '∓', '≤', '≥', '≠', '≈', '≡', '∞', 'γ', '√', '①', '②', '③', '④', '⑤', '⑥', '⑦', '⑧', '⑨', '–', '—', '_', '~', '>=', '->', '乙', '∇', '∂', 'λ']}
        
        # 2. 再处理数学符号和特殊字符
        for wrong, right in latex_patterns.items():
            text = re.sub(wrong, right, text)
            
        # 增加一个更智能的 O/o -> 0 替换，只在数字上下文中进行
        # 使用 \g<1> 语法避免 "\10" 被解析为第10组
        # 场景1: 数字O/o数字 -> 数字0数字 (e.g., "1O1" -> "101")
        text = re.sub(r'(\d)[Oo](\d)', r'\g<1>0\g<2>', text)
        # 场景2: 数字O/o -> 数字0 (e.g., "1O" -> "10")
        text = re.sub(r'(\d)[Oo]', r'\g<1>0', text)
        # 场景3: O/o数字 -> 0数字 (e.g., "O1" -> "01")
        text = re.sub(r'[Oo](\d)', r'0\g<1>', text)

        # 场景4: 去除题号后仅剩 "O/o" 的情况，视为数字 0
        # 例如："14. O"、"(14) o" 等。仅在填空题启用，避免影响普通文本。
        if question_id is not None:
            # 去除常见题号前缀格式
            def _strip_question_prefix(s: str, qid: int) -> str:
                s = s.strip()
                # 如 ^{14}.、$14$.
                s = re.sub(r'^\s*(\$)?\^?\{?' + str(qid) + r'\}?\$?[\.、。|]?\s*', '', s)
                # 如 (14) 、[14]
                s = re.sub(r'^\s*\(' + str(qid) + r'\)\s*', '', s)
                s = re.sub(r'^\s*\[' + str(qid) + r'\]\s*', '', s)
                return s.strip()

            remaining = _strip_question_prefix(text, question_id)
            # 若去题号后仅剩单个 O/o（允许尾部空格），则将末尾 O 替换为 0
            if re.fullmatch(r'[Oo]', remaining):
                text = re.sub(r'[Oo]\s*$', '0', text.strip())

        # 去除多余空格
        text = re.sub(r'\s+', ' ', text).strip()
        return text
    else:
        return text



