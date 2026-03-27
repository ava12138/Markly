import re
import json
from typing import Dict, Any, List, Tuple, Optional
import logging
from schemas import Question

logger = logging.getLogger(__name__)

def calculate_dynamic_thresholds(questions: List[Question], custom_threshold: Optional[float] = None) -> Tuple[float, Dict[int, float]]:
    """
    基于试卷题目信息动态计算对比阈值
    
    Args:
        questions: 题目列表
        custom_threshold: 可选的自定义阈值，如果提供，所有题目都使用此阈值
        
    Returns:
        (total_threshold, item_thresholds): 总分阈值和逐题阈值字典
    """
    if not questions:
        return 3.0, {}  # 默认值
    
    # 计算主观题数量
    subjective_count = sum(1 for q in questions if q.question_type == "subjective")
    
    # 1. 逐题阈值计算
    item_thresholds = {}
    for question in questions:
        question_id = question.id
        question_type = question.question_type
        
        if question_type == "fill_blank":
            # 填空题：不允许误差（即使有自定义阈值也强制为0）
            threshold = 0.0
        elif custom_threshold is not None:
            # 如果有自定义阈值，直接使用
            threshold = custom_threshold
        else:
            if question_type == "subjective":
                # 主观题：允许1分误差
                threshold = 1.0
            else:
                # 其他题型：默认1分误差
                threshold = 1.0
        
        item_thresholds[question_id] = threshold

    # 2. 总分阈值：主观题数量 × (自定义阈值 or 1分)
    # 如果没有主观题（或者未正确标记），回退到使用所有题目数量，或者至少为1以避免0阈值
    effective_count = subjective_count if subjective_count > 0 else len(questions)
    
    # 使用自定义阈值或默认1.0
    base_threshold = custom_threshold if custom_threshold is not None else 1.0
    total_threshold = effective_count * base_threshold
    
    return total_threshold, item_thresholds

def latex_formatter(text: str, question_type: str) -> str:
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
    
    # 检查是否包含函数样式 f(x)
    if re.search(r'[a-zA-Z]\([^)]*\)', text):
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

def latex_to_readable(latex_text: str) -> str:
    """将LaTeX数学表达式转换为人类可读的格式"""
    if not latex_text:
        return ""
    
    import re
    
    def convert_inline_math(match):
        math_content = match.group(1)
        return convert_math_latex_to_readable(math_content)
    
    result = latex_text
    # 处理行内数学公式 $...$
    result = re.sub(r'\$([^$]+)\$', convert_inline_math, result)
    
    return result

def readable_to_latex(readable_text: str) -> str:
    """将人类可读的数学表达式转换为LaTeX格式"""
    if not readable_text:
        return ""
    
    
    # 简单的转换：如果包含数学符号，就包装成LaTeX
    if any(char in readable_text for char in ['√', '^', '≥', '≤', '≠', '×', '÷', '±']):
        math_latex = convert_math_readable_to_latex(readable_text)
        return f"${math_latex}$"
    
    return readable_text

def convert_math_latex_to_readable(latex_math: str) -> str:
    """转换LaTeX数学表达式为可读格式"""
    import re
    
    result = latex_math
    
    # LaTeX到可读符号的转换
    conversions = {
        r'\\sqrt\{([^}]+)\}': r'√\1',
        r'\\frac\{([^}]+)\}\{([^}]+)\}': r'(\1)/(\2)',
        r'\\cdot': '×',
        r'\\geq': '≥',
        r'\\leq': '≤',
        r'\\neq': '≠',
        r'\\times': '×',
        r'\\div': '÷',
        r'\\pm': '±',
    }
    
    for pattern, replacement in conversions.items():
        result = re.sub(pattern, replacement, result)
    
    # 处理上标
    result = re.sub(r'\^\{([^}]+)\}', r'^\1', result)
    result = re.sub(r'\^([a-zA-Z0-9])', r'^\1', result)
    
    # 移除多余的花括号
    result = re.sub(r'\{([^}]+)\}', r'\1', result)
    
    return result.strip()

def convert_math_readable_to_latex(readable_math: str) -> str:
    """转换可读数学表达式为LaTeX格式"""
    import re
    
    result = readable_math
    
    # 可读符号到LaTeX的转换
    conversions = {
        r'√([a-zA-Z0-9\(\)]+)': r'\\sqrt{\1}',
        r'×': r'\\times ',
        r'≥': r'\\geq ',
        r'≤': r'\\leq ',
        r'≠': r'\\neq ',
        r'÷': r'\\div ',
        r'±': r'\\pm ',
    }
    
    for pattern, replacement in conversions.items():
        result = re.sub(pattern, replacement, result)
    
    # 处理上标
    result = re.sub(r'\^([a-zA-Z0-9]+)', r'^{\1}', result)
    
    return result.strip()

def extract_json_from_string(text: str) -> Dict[str, Any]:
    """
    从可能包含其他文本的字符串中提取第一个有效的JSON对象。
    尝试多种解析策略以提高成功率。
    """
    if not text or not text.strip():
        raise json.JSONDecodeError("空的响应内容", "", 0)
    
    logger.debug(f"开始解析JSON，文本长度: {len(text)}")
    
    def fix_json_escaping(json_str: str) -> str:
        """修复JSON字符串中的转义问题，特别是LaTeX公式中的反斜杠"""
        try:
            # 先尝试解析，如果成功就直接返回
            json.loads(json_str)
            return json_str
        except json.JSONDecodeError:
            # 如果失败，尝试修复转义问题
            fixed = json_str
            
            # 修复LaTeX公式中的反斜杠转义
            # 将 \x（其中x不是有效的JSON转义字符）替换为 \\x
            # JSON的有效转义字符: \\ \" \/ \b \f \n \r \t \uXXXX
            # 注意：这里需要更精确的处理，避免破坏已有的正确转义
            
            # 先处理LaTeX命令中的反斜杠
            # 匹配LaTeX命令，如 \begin, \frac, \ln 等
            latex_pattern = r'\\([a-zA-Z]+)'
            def fix_latex_command(match):
                command = match.group(1)
                # 对于LaTeX命令，需要双反斜杠
                return f'\\\\{command}'
            
            fixed = re.sub(latex_pattern, fix_latex_command, fixed)
            
            try:
                json.loads(fixed)
                logger.debug("JSON转义修复成功")
                return fixed
            except json.JSONDecodeError as e:
                logger.debug(f"JSON转义修复失败: {e}")
                # 如果还是失败，尝试更激进的修复
                try:
                    # 将所有反斜杠都转义（除了 Already 是双反斜杠的）
                    aggressive_fixed = re.sub(r'(?<!\\)\\(?!\\)', r'\\\\', fixed)
                    json.loads(aggressive_fixed)
                    logger.debug("激进JSON转义修复成功")
                    return aggressive_fixed
                except json.JSONDecodeError:
                    logger.debug("激进JSON转义修复也失败，返回原始字符串")
                    return json_str
    
    # 策略1: 查找 ```json ... ``` 代码块（改进的正则表达式）
    pattern = r"```json\s*(.*?)\s*```"
    matches = re.findall(pattern, text, re.DOTALL)
    if matches:
        logger.debug(f"找到 {len(matches)} 个JSON代码块")
        for i, json_str in enumerate(matches):
            json_str = json_str.strip()
            logger.debug(f"尝试解析JSON代码块 {i+1}: {json_str[:100]}...")
            
            # 尝试修复转义问题
            fixed_json_str = fix_json_escaping(json_str)
            
            try:
                result = json.loads(fixed_json_str)
                logger.debug(f"JSON代码块 {i+1} 解析成功")
                return result
            except json.JSONDecodeError as e:
                logger.warning(f"JSON代码块 {i+1} 解析失败: {e}")
                continue
    
    # 策略2: 使用更准确的方式查找JSON对象
    def find_json_objects(text):
        """查找文本中的所有完整JSON对象"""
        json_objects = []
        i = 0
        while i < len(text):
            if text[i] == '{':
                brace_count = 1
                start = i
                i += 1
                while i < len(text) and brace_count > 0:
                    if text[i] == '{':
                        brace_count += 1
                    elif text[i] == '}':
                        brace_count -= 1
                    i += 1
                if brace_count == 0:
                    json_objects.append(text[start:i])
            else:
                i += 1
        return json_objects
    
    json_candidates = find_json_objects(text)
    logger.debug(f"找到 {len(json_candidates)} 个JSON候选对象")
    
    for i, json_str in enumerate(json_candidates):
        json_str = json_str.strip()
        logger.debug(f"尝试解析JSON候选 {i+1}: {json_str[:100]}...")
        
        # 尝试修复转义问题
        fixed_json_str = fix_json_escaping(json_str)
        
        try:
            result = json.loads(fixed_json_str)
            logger.debug(f"JSON候选 {i+1} 解析成功")
            return result
        except json.JSONDecodeError as e:
            logger.warning(f"JSON候选 {i+1} 解析失败: {e}")
            continue
    
    # 策略3: 直接解析整个字符串
    try:
        logger.debug("尝试直接解析整个字符串为JSON")
        fixed_text = fix_json_escaping(text.strip())
        return json.loads(fixed_text)
    except json.JSONDecodeError as e:
        logger.debug(f"直接解析失败: {e}")
    
    # 策略4: 尝试修复常见的JSON格式问题
    try:
        logger.debug("尝试清理后解析JSON")
        # 移除可能的前缀和后缀文本，只保留JSON部分
        cleaned_text = text.strip()
        # 移除markdown代码块标记
        cleaned_text = re.sub(r'```(?:json)?\s*', '', cleaned_text)
        cleaned_text = re.sub(r'\s*```', '', cleaned_text)
        # 查找第一个{到最后一个}
        start = cleaned_text.find('{')
        end = cleaned_text.rfind('}')
        if start != -1 and end != -1 and end > start:
            json_str = cleaned_text[start:end+1]
            logger.debug(f"清理后的JSON: {json_str[:100]}...")
            
            # 尝试修复转义问题
            fixed_json_str = fix_json_escaping(json_str)
            return json.loads(fixed_json_str)
    except json.JSONDecodeError as e:
        logger.debug(f"清理后解析失败: {e}")
    
    # 策略5: 处理可能的编码和格式问题
    try:
        logger.debug("尝试处理编码和格式问题")
        # 移除可能的BOM和不可见字符
        cleaned_text = text.strip()
        # 移除BOM
        if cleaned_text.startswith('\ufeff'):
            cleaned_text = cleaned_text[1:]
        # 移除其他可能的不可见字符
        cleaned_text = re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', cleaned_text)
        
        # 尝试直接解析
        return json.loads(cleaned_text)
    except json.JSONDecodeError as e:
        logger.debug(f"编码处理解析失败: {e}")
    
    # 策略6: 尝试修复LaTeX公式中的特殊字符
    try:
        logger.debug("尝试修复LaTeX公式中的特殊字符")
        cleaned_text = text.strip()
        # 修复LaTeX公式中的反斜杠，但保留JSON转义字符
        # 将 \x（其中x不是有效的JSON转义字符）替换为 \\x
        cleaned_text = re.sub(r'\\(?![\\"/bfnrtu])', r'\\\\', cleaned_text)
        
        return json.loads(cleaned_text)
    except json.JSONDecodeError as e:
        logger.debug(f"LaTeX修复解析失败: {e}")
    
    # 所有策略都失败了
    logger.error(f"所有JSON解析策略都失败了")
    logger.error(f"原始文本前300字符: {repr(text[:300])}")
    raise json.JSONDecodeError(f"尝试了多种方式都无法解析JSON", text, 0)

def clean_recognition_text_for_matching(text: str, question_id: int) -> str:
    """
    清理OCR识别内容，用于填空题的正则匹配
    """
    if not text:
        return ""
    cleaned = text.strip()
    # 去除如“二、填空题”、“三、填空题”、“一、选择题”等大标题前缀
    cleaned = re.sub(r'^[一二三四五六七八九十百千万]+、[^\d\w\n]*[\u4e00-\u9fa5]+\s*', '', cleaned)
    # 先去除LaTeX题号格式，如 $^{13}$.、^{13}.、$13$.、14、等
    cleaned = re.sub(r'^(\$)?\^?\{?' + str(question_id) + r'\}?\$?[\.、。]?\s*', '', cleaned)
    # 修正：去除如 14. 0 这样的题号前缀，点/顿号/句号都支持
    cleaned = re.sub(r'^\^?\{?' + str(question_id) + r'\}?[\.、。]?\s*', '', cleaned)
    # 移除复杂的题前缀格式，包括：
    question_patterns = [
        rf"^[一二三四五六七八九十]+、[^0-9]*{question_id}[\.、。]\s*",
        rf"^{question_id}[\.、。|]\s*",  # 增加分隔符的支持
        rf"^l{question_id}[\.、。]\s*", 
        rf"^\({question_id}\)\s*",
        rf"^\[{question_id}\]\s*",
        rf"^{question_id}\)\s*",
        rf"^{question_id}\]\s*",
        rf"^{question_id}、\s*",  # 专门处理顿号分隔的情况
    ]
    for pattern in question_patterns:
        cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE)
    # 只去除首尾的$符号，不破坏中间内容
    if cleaned.startswith('$') and cleaned.endswith('$'):
        cleaned = cleaned[1:-1]
    # 去除 \boxed{} 命令，只保留内部内容
    cleaned = re.sub(r'\\boxed\{([^}]*)\}', r'\1', cleaned)
    # 只去除首尾的 LaTeX 包裹 \\( ... \\) 与 \\[ ... \\]，保留普通 () 和 [] 以便区分坐标/区间
    cleaned = re.sub(r'^\\\(([^)]*)\\\)$', r'\1', cleaned)
    cleaned = re.sub(r'^\\\[([^\]]*)\\\]$', r'\1', cleaned)
    # 去除常见LaTeX空格命令（如 \quad、\qquad、\;、\,、\!、\:）
    cleaned = re.sub(r'\\(quad|qquad|;|,|!|:)', '', cleaned)
    # 清理空白字符
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    # 去除首尾常见标点符号
    cleaned = cleaned.strip('.,;:，。；：')
    # 如果包含等号，保留完整等式，不进行数字提取
    if '=' in cleaned:
        # 优先保留完整的一条等式，避免被截断为 y=0 等不完整表达
        # 这个正则表达式会忽略括号内的逗号
        eqs = re.findall(r'[^,，;；\n]*\([^)]*\)[^,，;；\n]*=[^,，;；\n]*|[^,，;；\n]*=[^,，;；\n]*', cleaned)
        if eqs:
            cleaned = eqs[-1].strip()
            # 移除等式前的常见引导词
            cleaned = re.sub(r'^(则|所以|即|得|故|为)\s*', '', cleaned)
            # 再次移除首尾的$符号
            if cleaned.startswith('$') and cleaned.endswith('$'):
                cleaned = cleaned[1:-1]
        else:
            # 次优先匹配：仅提取位于行首或明确分隔符后的变量等式，且不允许其前面紧跟 + 或 -
            var_eqs = re.findall(r'(?:(?<=^)|(?<=[,，;；\s]))(?!\s*[+\-])([a-zA-Z]\s*=\s*[^,，;；\n]*)', cleaned)
            if var_eqs:
                cleaned = var_eqs[-1].strip()
            else:
                # 兜底：从最后一个等号前若干字符开始截取
                last_eq_pos = cleaned.rfind('=')
                if last_eq_pos != -1:
                    cleaned = cleaned[max(0, last_eq_pos-20):].strip()
    else:
        # 如果是纯数学表达式（如LaTeX），则不进行“最后一个数字”的提取
        if not _is_pure_math_expression(cleaned):
            # 优先提取最后一个数字作为最终答案
            match = re.search(r'(-?\s*\d+(?:\.\d+)?)(?=\s*[^\d]*$)', cleaned)
            if match:
                cleaned = match.group(1).replace(' ', '')  # 清理空格
            else:
                # 尝试计算表达式
                expr_match = re.search(r'(\d+)\s*-\s*(\d+)', cleaned)
                if expr_match:
                    num1, num2 = expr_match.groups()
                    result = int(num1) - int(num2)
                    cleaned = str(result)
                else:
                    # 没有数字，继续用原有逻辑
                    eqs = re.findall(r'(\$[^$]*=[^$]*\$|[^$。；;，,\n]*=[^$。；;，,\n]*)', cleaned)
                    for eq in reversed(eqs):
                        if 'x' in eq and 'y' in eq:
                            cleaned = re.sub(r'\$', '', eq).strip('.,;:，。；： ')
                            break
                    else:
                        # 没有xy方程，继续用原有逻辑
                        match = re.search(r'([a-zA-Z]\s*=\s*-?\d+(?:\.\d+)?|-?\d+(?:\.\d+)?)(?=[^\d]*$)', cleaned)
                        if match:
                            cleaned = match.group(1)
    return cleaned

def strip_leading_question_number(text: str) -> str:
    """
    去除识别内容前面的题号（如18.、18 .、18、解:等），返回正文内容。
    """
    pattern = r'^\s*\d+\s*[\.|、|,|，|。]?\s*(解|解:|答:|解答)?\s*'
    return re.sub(pattern, '', text, count=1)


def is_blank_answer(ans: str) -> bool:
    """
    判断答案是否为空，先去除题号后再判断。
    """
    if not ans or not ans.strip():
        return True
    text = ans.strip()
    # 增强：去除章节标题（如“一、填空题”、“三、解答题”等），避免其与题号组合被误判为非空
    text = re.sub(r'^[一二三四五六七八九十百千万]+、[^\d\w\n]*[\u4e00-\u9fa5]+\s*', '', text)
    # 然后再去除题号与“解/答:”等前缀
    s = strip_leading_question_number(text)
    # 1. 仅有“解”、“解:”、“解答”、“答:”
    if s in {"解", "解:", "解答", "答:"}:
        return True
    # 2. 仅有空格、标点
    if re.fullmatch(r'[\s.,:;，。；：、]*', s):
        return True
    # 3. 仅有无效关键词
    blank_phrases = {"无", "不会", "未答", "未作答", "空", "未填写"}
    if s in blank_phrases:
        return True
    # 4. 仅有乱码（可根据实际情况扩展）
    if len(s) <= 3 and not re.search(r'[\u4e00-\u9fa5a-zA-Z0-9]', s):
        return True
    return False

def latex_frac_to_python_expr(expr_str: str) -> str:
    """
    将所有\frac{a}{b}x替换为((a)/(b))*x，支持连乘和多项式，并将1x、-1x、2y等替换为1*x、-1*x、2*y。
    对于纯数字latex表达式不做处理。
    额外容忍空格：支持 \frac { 1 } { 2 } 与 \frac{1}{2}。
    修复常见OCR拼写：\frad -> \frac。
    """
    import re
    # 如果是纯数字，直接返回
    if re.fullmatch(r'-?\d+(\.\d+)?', expr_str.strip()):
        return expr_str.strip()
    # 修复常见OCR错误：\frad -> \frac
    expr_str = re.sub(r'\\frad\b', r'\\frac', expr_str)
    # 先处理\frac{a}{b}后跟变量或括号的情况，容忍空格
    expr_str = re.sub(r'\\frac\s*\{\s*([^}]+)\s*\}\s*\{\s*([^}]+)\s*\}\s*([a-zA-Z(])', r'((\1)/(\2))*\3', expr_str)
    # 再处理单独的\frac{a}{b}，容忍空格
    expr_str = re.sub(r'\\frac\s*\{\s*([^}]+)\s*\}\s*\{\s*([^}]+)\s*\}', r'((\1)/(\2))', expr_str)
    # 替换^为**
    expr_str = expr_str.replace('^', '**')
    # 修复 **{...} 为 **(...)
    expr_str = re.sub(r'\*\*\s*\{\s*([^}]+)\s*\}', r'**(\1)', expr_str)
    # 处理括号内的分数形式，如(1/2)x -> (1/2)*x
    expr_str = re.sub(r'\(([^)]+/[^)]+)\)\s*([a-zA-Z])', r'(\1)*\2', expr_str)
    # 替换1x、-1x、2y等为1*x、-1*x、2*y
    expr_str = re.sub(r'(?<![\w*])(-?\d+)\s*([a-zA-Z])', r'\1*\2', expr_str)
    return expr_str

def latex_to_sympy_expr(expr_str: str):
    """
    将LaTeX表达式转为python表达式后用sympy解析
    """
    from sympy import sympify
    expr_str = latex_frac_to_python_expr(expr_str)
    try:
        return sympify(expr_str)
    except Exception:
        return None


def to_slope_intercept(equation_str: str) -> str:
    """
    将一元一次方程（只含x和y，且关于y一次）转为 y=mx+b 形式。
    仅支持形如 ax+by+c=0 或 ax+by=c 或 y=mx+b 等常见直线方程。
    返回 y=mx+b 右侧表达式字符串，失败返回None。
    """
    try:
        from sympy import symbols, Eq, solve, simplify, sympify
        x, y = symbols('x y')
        # 只保留等号两边
        if '=' not in equation_str:
            return None
        left, right = equation_str.split('=', 1)
        left = left.strip()
        right = right.strip()
        # 兼容等号两边末尾带标点的情况
        left = left.rstrip('.,;:')
        right = right.rstrip('.,;:')
        # 构造等式
        eq = Eq(
            sympify(latex_frac_to_python_expr(left)),
            sympify(latex_frac_to_python_expr(right))
        )
        # 尝试对y求解
        sol = solve(eq, y)
        if not sol:
            return None
        # 只支持唯一解
        expr = sol[0]
        # 返回 y=mx+b 右侧表达式
        return str(simplify(expr))
    except Exception:
        return None

def simple_answer_match_legacy(student_answer: str, standard_answer: str, question_id: int) -> bool:
    """
    填空题简单答案匹配，支持数学表达式等价判断、一元一次方程斜截式等价判断和坐标点匹配。
    """
    if not student_answer or not standard_answer:
        return False
    
    # 预处理：去除$符号但保留括号结构用于坐标点检测
    def preprocess_for_coordinate_check(text: str) -> str:
        text = text.strip()
        text = re.sub(r'\$+([^$]+)\$+', r'\1', text)
        text = text.strip(' ,.;:!?。；，：！、')
        return text
    
    preprocessed_student = preprocess_for_coordinate_check(student_answer)
    preprocessed_standard = preprocess_for_coordinate_check(standard_answer)
    
    # 1.5 坐标点匹配 - 在清理之前先检查
    if _is_coordinate_format(preprocessed_student) and _is_coordinate_format(preprocessed_standard):
        return _match_coordinates(preprocessed_student, preprocessed_standard)
    
    # 清理学生答案
    cleaned_student = clean_recognition_text_for_matching(student_answer, question_id)
    # 标准化标准答案
    normalized_standard = standard_answer.strip()
    normalized_standard = re.sub(r'\$+([^$]+)\$+', r'\1', normalized_standard)
    normalized_standard = normalized_standard.strip(' ,.;:!?。；，：！、')
    
    if not cleaned_student or not normalized_standard:
        return False
    
    # 1. 字符串比较
    if cleaned_student.lower() == normalized_standard.lower():
        return True
    
    # 2. 数值比较
    try:
        student_num = float(cleaned_student.replace(' ', ''))
        standard_num = float(normalized_standard.replace(' ', ''))
        return abs(student_num - standard_num) < 1e-6
    except (ValueError, TypeError):
        pass
    
    if re.fullmatch(r'-?\d+(\.\d+)?', cleaned_student):
        try:
            student_num = float(cleaned_student)
            standard_num = float(normalized_standard)
            return abs(student_num - standard_num) < 1e-6
        except Exception:
            pass
    
    # 2.2 等式右侧/左侧为标准答案
    if '=' in cleaned_student:
        left, right = map(str.strip, cleaned_student.split('=', 1))
        # 去除末尾标点
        right = right.rstrip('.,;:')
        left = left.rstrip('.,;:')
        # 只在标准答案为纯数字时启用
        if re.fullmatch(r'-?\d+(?:\.\d+)?', normalized_standard):
            # 使用数学表达式等价比较，而不是字符串比较
            try:
                from sympy import simplify
                expr_right = latex_to_sympy_expr(right)
                expr_left = latex_to_sympy_expr(left)
                if expr_right is not None:
                    result_right = simplify(expr_right)
                    if result_right.is_number and abs(float(result_right) - float(normalized_standard)) < 1e-6:
                        return True
                if expr_left is not None:
                    result_left = simplify(expr_left)
                    if result_left.is_number and abs(float(result_left) - float(normalized_standard)) < 1e-6:
                        return True
            except Exception:
                # 如果数学解析失败，回退到字符串比较
                if right == normalized_standard or left == normalized_standard:
                    return True
    
    # 2.5 一元一次方程斜截式等价判断
    # 仅当两边都包含=号且含有y时才进行
    if '=' in cleaned_student and '=' in normalized_standard and ('y' in cleaned_student and 'y' in normalized_standard):
        student_slope = to_slope_intercept(cleaned_student)
        standard_slope = to_slope_intercept(normalized_standard)
        if student_slope is not None and standard_slope is not None:
            try:
                from sympy import simplify
                if simplify(student_slope + '-(' + standard_slope + ')') == 0:
                    return True
            except Exception:
                pass
    
    # 3. 数学表达式等价判断（改进版）
    try:
        from sympy import simplify
        
        # 标准化处理：统一LaTeX命令和空格
        normalized_student = _normalize_math_expression(cleaned_student)
        normalized_standard_expr = _normalize_math_expression(normalized_standard)
        
        expr1 = latex_to_sympy_expr(normalized_student)
        expr2 = latex_to_sympy_expr(normalized_standard_expr)
        if expr1 is not None and expr2 is not None:
            diff = simplify(expr1 - expr2)
            if diff == 0:
                return True
        
        diff_r = None
        if '=' in normalized_student and '=' in normalized_standard_expr:
            left1, right1 = map(str.strip, normalized_student.split('=', 1))
            left2, right2 = map(str.strip, normalized_standard_expr.split('=', 1))
            expr1_r = latex_to_sympy_expr(right1)
            expr2_r = latex_to_sympy_expr(right2)
            # 规范化右侧再比较
            normalized_student_rhs = normalize_differential(right1)
            normalized_standard_rhs = normalize_differential(right2)
            # 严格限制右侧的微分符号集合与标准一致（避免出现 dt、dz 等额外符号）
            rhs_ops_student = set(re.findall(r"d[a-zA-Z]", normalized_student_rhs))
            rhs_ops_standard = set(re.findall(r"d[a-zA-Z]", normalized_standard_rhs))
            if rhs_ops_student != rhs_ops_standard:
                return False
            if compare_by_coefficients(normalized_student_rhs, normalized_standard_rhs):
                return True
            if normalized_student_rhs == normalized_standard_rhs:
                return True
            if "+" in normalized_student_rhs and "+" in normalized_standard_rhs:
                st_terms = [t.strip() for t in normalized_student_rhs.split("+")]
                std_terms = [t.strip() for t in normalized_standard_rhs.split("+")]
                if sorted(st_terms) == sorted(std_terms):
                    return True
            # 符号备选比较（右侧表达式）
            try:
                from sympy import simplify
                expr1 = latex_to_sympy_expr(normalized_student_rhs)
                expr2 = latex_to_sympy_expr(normalized_standard_rhs)
                if expr1 is not None and expr2 is not None and simplify(expr1 - expr2) == 0:
                    return True
            except Exception:
                pass
            return False
            
            # 检查是否相差一个非零常数倍数
            try:
                ratio = simplify(student_expr / standard_expr)
                if ratio.is_number and ratio != 0:
                    return True
            except:
                pass
                
    except Exception as e:
        logger.debug(f"线性方程匹配失败: {e}")
    
    return False


def _is_coordinate_format(text: str) -> bool:
    """
    判断文本是否为坐标格式 (a, b)
    仅支持圆括号或无括号的坐标格式，明确排除方括号 []，避免与区间混淆。
    """
    if not text:
        return False
    text = text.strip()
    # 匹配 (数字/表达式, 数字/表达式) 格式（圆括号）
    pattern1 = r'^\s*\(\s*[^,]+\s*,\s*[^,]+\s*\)\s*$'
    # 匹配 数字/表达式, 数字/表达式 格式（无括号），排除方括号和等号
    pattern2 = r'^\s*[^,()\[\]=]+\s*,\s*[^,()\[\]=]+\s*$'
    return bool(re.match(pattern1, text)) or bool(re.match(pattern2, text))


def _match_coordinates(student_coord: str, standard_coord: str) -> bool:
    """
    匹配坐标点，支持数学表达式等价判断
    """
    try:
        from sympy import simplify
        
        # 提取坐标值
        student_parts = _extract_coordinate_parts(student_coord)
        standard_parts = _extract_coordinate_parts(standard_coord)
        
        if not student_parts or not standard_parts:
            return False
        
        student_x, student_y = student_parts
        standard_x, standard_y = standard_parts
        
        # 对每个坐标分量进行等价判断
        x_match = _match_coordinate_component(student_x, standard_x)
        y_match = _match_coordinate_component(student_y, standard_y)
        
        return x_match and y_match
    except Exception:
        return False


def _extract_coordinate_parts(coord_text: str) -> tuple:
    """
    从坐标文本中提取x和y分量
    """
    try:
        # 去除外层括号和$符号
        coord_text = coord_text.strip()
        coord_text = re.sub(r'^\$?(.*?)\$?$', r'\1', coord_text)
        coord_text = re.sub(r'^\((.*)\)$', r'\1', coord_text)
        
        # 按逗号分割
        parts = coord_text.split(',')
        if len(parts) != 2:
            return None
        
        x_part = parts[0].strip()
        y_part = parts[1].strip()
        
        return (x_part, y_part)
    except Exception:
        return None


def _match_coordinate_component(student_comp: str, standard_comp: str) -> bool:
    """
    匹配坐标的单个分量
    """
    try:
        from sympy import simplify
        
        # 标准化处理
        student_comp = _normalize_math_expression(student_comp)
        standard_comp = _normalize_math_expression(standard_comp)
        
        # 字符串比较
        if student_comp.lower() == standard_comp.lower():
            return True
        
        # 数值比较
        try:
            student_num = float(student_comp)
            standard_num = float(standard_comp)
            return abs(student_num - standard_num) < 1e-6
        except (ValueError, TypeError):
            pass
        
        # 数学表达式等价判断
        expr1 = latex_to_sympy_expr(student_comp)
        expr2 = latex_to_sympy_expr(standard_comp)
        if expr1 is not None and expr2 is not None:
            diff = simplify(expr1 - expr2)
            return diff == 0
        
        return False
    except Exception:
        return False


def _normalize_math_expression(expr: str) -> str:
    """
    标准化数学表达式，统一LaTeX命令和空格处理
    """
    if not expr:
        return ""
    
    # 去除多余空格
    expr = re.sub(r'\s+', ' ', expr).strip()
    
    # 统一LaTeX命令：sin/cos/tan等
    latex_commands = {
        r'\\sin': 'sin',
        r'\\cos': 'cos', 
        r'\\tan': 'tan',
        r'\\log': 'log',
        r'\\ln': 'ln',
        r'\\sqrt': 'sqrt',
    }
    
    for latex_cmd, simple_cmd in latex_commands.items():
        expr = re.sub(latex_cmd + r'\b', simple_cmd, expr)
    
    # 统一空格：在运算符前后添加空格
    expr = re.sub(r'([+\-*/=])', r' \1 ', expr)
    expr = re.sub(r'\s+', ' ', expr).strip()
    
    return expr


def simple_answer_match(student_answer: str, standard_answer: str, question_id: int) -> bool:
    """
    填空题答案匹配函数，支持 LaTeX 格式的数学表达式等价判断、线性方程、坐标点、区间和微分方程匹配。
    
    专门优化四类标准答案的匹配：
    1. 线性方程：$y = \frac{1}{2}x - 1$
    2. 坐标点：$(0, \frac{1}{2})$
    3. 区间：$0 < x < \frac{1}{2}$ 或 $(0, \frac{1}{2})$
    4. 微分方程：$2xydx + (x^2 - \sin y)dy$
    
    保持原始 LaTeX 格式，直接使用 latex_to_sympy_expr 进行解析。
    """
    if not student_answer or not standard_answer:
        return False
    
    # 预处理：去除$符号但保留括号结构用于坐标点或区间检测
    def preprocess_for_coordinate_or_interval(text: str) -> str:
        text = text.strip()
        text = re.sub(r'\$+([^$]+)\$+', r'\1', text)
        text = text.strip(' ,.;:!?。；，：！、')
        return text
    
    preprocessed_student = preprocess_for_coordinate_or_interval(student_answer)
    preprocessed_standard = preprocess_for_coordinate_or_interval(standard_answer)
    
    # 1. 坐标点匹配 - 在清理之前先检查，保持括号结构
    if _is_coordinate_format(preprocessed_student) and _is_coordinate_format(preprocessed_standard):
        return _match_coordinates(preprocessed_student, preprocessed_standard)
    
    # 2. 区间匹配 - 支持不等式形式与括号形式 (a, b)
    if _is_interval_format(preprocessed_student) and _is_interval_format(preprocessed_standard):
        # 单向宽松匹配：如果标准是左右都开 (a,b)，学生左开右闭 (a,b] / 0<x\le b / x\in(a,b] 也算正确
        # 直接调用区间匹配函数，内部已处理该规则
        return _match_intervals(preprocessed_student, preprocessed_standard)
    
    # 3. 线性方程匹配 - 检测是否为一元一次方程形式
    if _is_linear_equation(preprocessed_student) and _is_linear_equation(preprocessed_standard):
        return _match_linear_equations(preprocessed_student, preprocessed_standard)
    
    # 4. 微分方程匹配 - 检测是否为微分方程形式  
    if _is_differential_equation(preprocessed_student) and _is_differential_equation(preprocessed_standard):
        return _match_differential_equations(preprocessed_student, preprocessed_standard)
    
    # 5. 通用匹配 - 使用原始 LaTeX 格式
    normalized_standard = standard_answer.strip()
    normalized_standard = re.sub(r'\$+([^$]+)\$+', r'\1', normalized_standard)
    normalized_standard = normalized_standard.strip(' ,.;:!?。；，：！、')
    cleaned_student = preprocessed_student
    
    if not cleaned_student or not normalized_standard:
        return False
    
    # 5.1 字符串比较（忽略多余空格差异）
    if re.sub(r"\s+", " ", cleaned_student.lower()).strip() == re.sub(r"\s+", " ", normalized_standard.lower()).strip():
        return True
    
    # 5.2 数值比较
    try:
        student_num = float(cleaned_student.replace(' ', ''))
        standard_num = float(normalized_standard.replace(' ', ''))
        return abs(student_num - standard_num) < 1e-6
    except (ValueError, TypeError):
        pass
    
    # 5.3 数学表达式等价判断
    try:
        from sympy import simplify
        normalized_student_expr = _normalize_math_expression(cleaned_student)
        normalized_standard_expr = _normalize_math_expression(normalized_standard)
        expr1 = latex_to_sympy_expr(normalized_student_expr)
        expr2 = latex_to_sympy_expr(normalized_standard_expr)
        if expr1 is not None and expr2 is not None:
            diff = simplify(expr1 - expr2)
            if diff == 0:
                return True
        # 等式形式比较
        if '=' in normalized_student_expr and '=' in normalized_standard_expr:
            left1, right1 = map(str.strip, normalized_student_expr.split('=', 1))
            left2, right2 = map(str.strip, normalized_standard_expr.split('=', 1))
            expr1_r = latex_to_sympy_expr(right1)
            expr2_r = latex_to_sympy_expr(right2)
            if expr1_r is not None and expr2_r is not None and simplify(expr1_r - expr2_r) == 0:
                return True
            expr1_l = latex_to_sympy_expr(left1)
            expr2_l = latex_to_sympy_expr(left2)
            # 左侧相同不足以判为匹配，需结合右侧整体等价
            if (expr1_l is not None and expr2_r is not None and simplify(expr1_l - expr2_r) == 0 and
                expr1_r is not None and expr2_l is not None and simplify(expr1_r - expr2_l) == 0):
                return True
    except Exception:
        pass
    
    return False


def _is_linear_equation(text: str) -> bool:
    """
    判断是否为线性方程形式
    """
    import re
    
    # 包含y和x，且有等号，但不包含微分方程特征
    if not ('y' in text and 'x' in text and '=' in text):
        return False
    
    # 如果包含LaTeX分数，先检查是否只是分数中的^符号
    if '\\frac{' in text:
        # 移除LaTeX分数部分，再检查剩余部分是否有^符号
        temp_text = re.sub(r'\\frac\{([^}]+)\}\{([^}]+)\}', '(NUM)', text)
        if '^' in temp_text:
            return False
    elif '^' in text:
        return False
    
    # 排除其他微分方程特征
    diff_patterns = [
        r'd[xy]',  # dx, dy
        r'exp',    # 指数函数
        r'e\^',    # e的指数
        r'sin|cos|tan',  # 三角函数
        r'\bC\b',        # 常数C（作为独立单词）
    ]
    
    for pattern in diff_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return False
    
    return True


def _match_linear_equations(student_eq: str, standard_eq: str) -> bool:
    """
    匹配线性方程的等价性
    """
    try:
        # 转换为斜截式进行比较
        student_slope = to_slope_intercept(student_eq)
        standard_slope = to_slope_intercept(standard_eq)
        
        if student_slope is not None and standard_slope is not None:
            from sympy import simplify
            if simplify(student_slope + '-(' + standard_slope + ')') == 0:
                return True
        
        # 如果斜截式转换失败，尝试符号表达式比较
        from sympy import simplify, symbols
        x, y = symbols('x y')
        
        # 将等式转换为 f(x,y) = 0 的形式
        def equation_to_expr(eq):
            if '=' not in eq:
                return None
            left, right = eq.split('=', 1)
            left_expr = latex_to_sympy_expr(left.strip())
            right_expr = latex_to_sympy_expr(right.strip())
            if left_expr is not None and right_expr is not None:
                return left_expr - right_expr
            return None
        
        student_expr = equation_to_expr(student_eq)
        standard_expr = equation_to_expr(standard_eq)
        
        if student_expr is not None and standard_expr is not None:
            # 检查两个表达式是否等价（相差一个常数倍数）
            diff = simplify(student_expr - standard_expr)
            if diff == 0:
                return True
            
            # 检查是否相差一个非零常数倍数
            try:
                ratio = simplify(student_expr / standard_expr)
                if ratio.is_number and ratio != 0:
                    return True
            except:
                pass
                
    except Exception as e:
        logger.debug(f"线性方程匹配失败: {e}")
    
    return False


def _is_differential_equation(text: str) -> bool:
    """
    判断是否为微分方程形式
    """
    import re
    
    # 如果包含LaTeX分数，先检查是否只是分数中的符号
    if '\\frac{' in text:
        # 移除LaTeX分数部分，再检查剩余部分
        temp_text = re.sub(r'\\frac\{([^}]+)\}\{([^}]+)\}', '(NUM)', text)
        # 检查是否包含微分方程特征
        patterns = [
            r'e\^',      # e的指数
            r'exp\(',    # exp函数
            r'\\sin|\\cos|\\tan|sin|cos|tan',  # 三角函数（支持LaTeX格式）
            r'\bC\b',    # 常数C（作为独立单词）
            r'd[a-zA-Z]',    # 任意单字母微分：dx, dy, dz 等
            r'\^'        # 指数符号
        ]
        
        for pattern in patterns:
            if re.search(pattern, temp_text, re.IGNORECASE):
                return True
        return False
    
    # 包含指数函数、三角函数、常数C等特征，或包含任意单字母微分 d?（dx, dy, dz 等）
    patterns = [
        r'e\^',      # e的指数
        r'exp\(',    # exp函数
        r'\\sin|\\cos|\\tan|sin|cos|tan',  # 三角函数（支持LaTeX格式）
        r'\bC\b',    # 常数C（作为独立单词）
        r'd[a-zA-Z]',    # dx, dy, dz 等
        r'\^'        # 指数符号
    ]
    
    for pattern in patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return True
    return False


def _match_differential_equations(student_eq: str, standard_eq: str) -> bool:
    """
    匹配微分方程的等价性：支持展开形式、变量顺序变化、项顺序变化；
    忽略 dx/dy 的相对顺序，并保持语义等价（按 dx 与 dy 的系数表达式进行比较）。
    """
    try:
        # 改进的标准化处理：强化 dx/dy 的位置规范化与项级重排
        def normalize_differential(eq):
            # 统一空格
            eq = re.sub(r"\s+", " ", eq)
            # 统一LaTeX命令
            eq = re.sub(r"\\sin\b", "sin", eq)
            eq = re.sub(r"\\cos\b", "cos", eq)
            eq = re.sub(r"\\tan\b", "tan", eq)
            # 统一LaTeX分数格式（容忍空格）
            eq = re.sub(r"\\frac\s*\{\s*([^}]+)\s*\}\s*\{\s*([^}]+)\s*\}", r"\1/\2", eq)
            # 统一指数表示法
            eq = re.sub(r"e\^\{([^}]+)\}", r"e^(\1)", eq)
            eq = re.sub(r"e\^([a-zA-Z0-9]+)", r"e^(\1)", eq)
            eq = re.sub(r"exp\(([^)]+)\)", r"e^(\1)", eq)
            # 移除显式乘号
            eq = re.sub(r"\*", " ", eq)
            # 函数调用统一（先移除括号，稍后再解析系数时再补回）
            eq = re.sub(r"sin\s*\(\s*([^)]+)\s*\)", r"sin \1", eq)
            eq = re.sub(r"cos\s*\(\s*([^)]+)\s*\)", r"cos \1", eq)
            eq = re.sub(r"tan\s*\(\s*([^)]+)\s*\)", r"tan \1", eq)
            # 指数符号附近空格统一
            eq = re.sub(r"\s*\^\s*", "^", eq)
            # 函数名后的多余空格统一
            eq = re.sub(r"\b(sin|cos|tan)\s+", r"\1 ", eq)
            # 标准化括号周围的空格
            eq = re.sub(r"\s*\(\s*", "(", eq)
            eq = re.sub(r"\s*\)\s*", ")", eq)
            # 全局空格统一
            eq = re.sub(r"\s+", " ", eq).strip()

            # 规范单项：将 dx/dy 置于项末尾；将 dy(expr)/dx(expr) 变为 (expr)dy/(expr)dx；压缩变量乘积中的空格
            def canonicalize_term(term: str) -> str:
                t = term.strip()
                # 将 dy(...) / dx(...) 变为 (...)dy / (...)dx
                t = re.sub(r"^(d[a-zA-Z])\s*\(\s*([^)]+)\s*\)$", r"(\2)\1", t)
                # 若以 dx/dy 开头：dx 2 x y -> 2 x y dx
                t = re.sub(r"^(d[a-zA-Z])\s+(.*)$", r"\2 \1", t)
                # 若中间存在 dx/dy，则移至末尾
                m = re.search(r"\b(d[a-zA-Z])\b", t)
                if m:
                    op = m.group(1)
                    t_wo = (t[:m.start()] + t[m.end():]).strip()
                    t_wo = re.sub(r"\s+", " ", t_wo)
                    t = (t_wo + " " + op).strip()
                # 压缩变量乘积：移除除函数参数和指数外的变量间空格
                old_t = None
                while old_t != t:
                    old_t = t
                    # 仅压缩数字-变量或变量-数字之间的空格，避免将函数名如 sin y 压缩为 siny
                    t = re.sub(r"([0-9])\s+([a-zA-Z])", r"\1\2", t)
                    t = re.sub(r"([a-zA-Z])\s+([0-9])", r"\1\2", t)
                # 将变量与 dx/dy 紧凑连接：2xy dx -> 2xydx
                t = re.sub(r"([a-zA-Z0-9]+)\s+(d[a-zA-Z])", r"\1\2", t)
                # 括号空格再统一
                t = re.sub(r"\s*\(\s*", "(", t)
                t = re.sub(r"\s*\)\s*", ")", t)
                # 最终空格统一
                t = re.sub(r"\s+", " ", t).strip()
                return t

            # 顶层按 + 和 - 号拆分（保留括号内的符号），并记录每项符号
            signed_parts = []
            depth = 0
            buf = []
            current_sign = 1
            for ch in eq:
                if ch == '(':
                    depth += 1
                elif ch == ')':
                    depth = max(depth - 1, 0)
                if depth == 0 and ch in '+-':
                    part = ''.join(buf).strip()
                    if part:
                        signed_parts.append((current_sign, part))
                    buf = []
                    current_sign = 1 if ch == '+' else -1
                else:
                    buf.append(ch)
            tail = ''.join(buf).strip()
            if tail:
                signed_parts.append((current_sign, tail))

            if signed_parts:
                # 逐项规范化，并按符号重组字符串
                normalized_terms = []
                for sgn, x in signed_parts:
                    ct = canonicalize_term(x)
                    normalized_terms.append((sgn, ct))
                # 组装：首项保留其符号，后续项用 + 或 - 连接
                eq_parts = []
                if normalized_terms:
                    sgn0, ct0 = normalized_terms[0]
                    eq_parts.append(ct0 if sgn0 == 1 else f"-{ct0}")
                    for sgn, ct in normalized_terms[1:]:
                        if sgn == 1:
                            eq_parts.append(f"+ {ct}")
                        else:
                            eq_parts.append(f"- {ct}")
                eq = " ".join(eq_parts)
            else:
                eq = canonicalize_term(eq)

            eq = re.sub(r"\s+", " ", eq).strip()
            return eq

        # 解析 dx/dy 的系数并进行等价比较
        def compare_by_coefficients(eq1: str, eq2: str) -> bool:
            # 顶层拆分：同时保留项的符号
            def split_top_level_sum(s: str):
                parts = []
                depth = 0
                buf = []
                sign = 1
                i = 0
                while i < len(s):
                    ch = s[i]
                    if ch == '(':
                        depth += 1
                    elif ch == ')':
                        depth = max(depth - 1, 0)
                    if depth == 0 and ch in '+-':
                        part = ''.join(buf).strip()
                        if part:
                            parts.append((sign, part))
                        buf = []
                        sign = 1 if ch == '+' else -1
                    else:
                        buf.append(ch)
                    i += 1
                tail = ''.join(buf).strip()
                if tail:
                    parts.append((sign, tail))
                return parts

            def parse_coeffs(eq: str):
                from sympy import symbols, sin, cos, tan
                from sympy.parsing.sympy_parser import (
                    parse_expr, standard_transformations,
                    implicit_multiplication_application, convert_xor
                )
                transformations = (standard_transformations + (implicit_multiplication_application, convert_xor))
                x, y = symbols('x y')
                local = {'x': x, 'y': y, 'sin': sin, 'cos': cos, 'tan': tan}

                # 规范化一次，确保 dx/dy 在项尾部
                eq_norm = normalize_differential(eq)
                items = split_top_level_sum(eq_norm)
                acc = {'dx': None, 'dy': None}

                for sgn, term in items:
                    # 找到 dx/dy
                    # 捕获项内最后一个微分符号（canonicalize_term 已将 dx/dy 置于项末尾，但也兼容粘连写法）
                    m_iter = list(re.finditer(r"(d[a-zA-Z])", term))
                    if not m_iter:
                        # 非微分项，跳过
                        continue
                    m = m_iter[-1]
                    op = m.group(1)
                    # 仅解析 dx 与 dy 的系数，忽略其他微分符号（如 dz、dt）
                    if op not in ("dx", "dy"):
                        continue
                    # 去掉微分符号，留下系数字符串（支持粘连写法，如 2xydx / x^2dy / sin ydy）
                    coeff_str = (term[:m.start()] + term[m.end():]).strip()
                    # 恢复函数参数括号：sin y -> sin(y)，同时避免将已存在的括号二次处理
                    coeff_str = re.sub(r"\b(sin|cos|tan)\s*\(\s*([^)]+)\s*\)", r"\1(\2)", coeff_str)
                    coeff_str = re.sub(r"\b(sin|cos|tan)\s+([A-Za-z][A-Za-z0-9]*)\b", r"\1(\2)", coeff_str)
                    # LaTeX 分数转 python，并将 ^ 转为 **，数字与变量显式乘法
                    coeff_str = latex_frac_to_python_expr(coeff_str)
                    try:
                        coeff_expr = parse_expr(coeff_str, transformations=transformations, local_dict=local)
                    except Exception:
                        return None
                    if acc[op] is None:
                        acc[op] = sgn * coeff_expr
                    else:
                        acc[op] = acc[op] + sgn * coeff_expr
                return acc

            from sympy import simplify
            # 若存在等式，校验左侧是否为 d<变量>，不强制与另一式相同；统一按右侧解析系数
            def split_equation(s: str):
                if '=' in s:
                    left, right = map(str.strip, s.split('=', 1))
                    return left, right
                return None, s
            lhs1, rhs1 = split_equation(eq1)
            lhs2, rhs2 = split_equation(eq2)

            def _valid_lhs(lhs):
                if lhs is None:
                    return True
                return bool(re.fullmatch(r"\s*d[a-zA-Z]\s*", lhs))

            if not _valid_lhs(lhs1) or not _valid_lhs(lhs2):
                return False

            # 使用右侧进行系数解析；若没有等式，则用整条表达式
            rhs1_use = rhs1 if lhs1 is not None else eq1
            rhs2_use = rhs2 if lhs2 is not None else eq2

            rhs1_norm = normalize_differential(rhs1_use)
            rhs2_norm = normalize_differential(rhs2_use)
            # 右侧不得包含除 dx/dy 之外的微分符号
            extras1 = {d for d in re.findall(r"(d[a-zA-Z])", rhs1_norm) if d not in ("dx", "dy")}
            extras2 = {d for d in re.findall(r"(d[a-zA-Z])", rhs2_norm) if d not in ("dx", "dy")}
            if extras1 or extras2:
                return False

            c1 = parse_coeffs(rhs1_use)
            c2 = parse_coeffs(rhs2_use)
            if not c1 or not c2 or c1['dx'] is None or c1['dy'] is None or c2['dx'] is None or c2['dy'] is None:
                return False
            return simplify(c1['dx'] - c2['dx']) == 0 and simplify(c1['dy'] - c2['dy']) == 0

        # 先按系数解析进行比较（最鲁棒，保留等式左侧结构）
        if compare_by_coefficients(student_eq, standard_eq):
            return True

        normalized_student = normalize_differential(student_eq)
        normalized_standard = normalize_differential(standard_eq)

        # 直接字符串比较（在规范化后可能已一致）
        if normalized_student == normalized_standard:
            return True

        # 尝试项的重新排列比较 (对于加法表达式)
        if "+" in normalized_student and "+" in normalized_standard:
            student_terms = [term.strip() for term in normalized_student.split("+")]
            standard_terms = [term.strip() for term in normalized_standard.split("+")]
            if sorted(student_terms) == sorted(standard_terms):
                return True

        # 尝试符号表达式比较 (作为备选方案)
        try:
            from sympy import simplify
            student_expr = latex_to_sympy_expr(normalized_student)
            standard_expr = latex_to_sympy_expr(normalized_standard)
            if student_expr is not None and standard_expr is not None:
                diff = simplify(student_expr - standard_expr)
                if diff == 0:
                    return True
        except Exception:
            pass  # 符号比较失败时继续其他方法

    except Exception as e:
        logger.debug(f"微分方程匹配出错: {e}")

    return False


def _is_interval_format(text: str) -> bool:
    """
    判断是否为区间格式：
    - 不等式形式：a < x < b、a \le x \le b、x > a, x < b 等
    - 括号形式： (a, b), [a, b], (a, b], [a, b)
    - 集合成员形式：x \in (a, b)、x ∈ (a, b) 等
    支持 LaTeX 分数与空格。
    """
    if not text:
        return False
    t = text.strip()
    t = re.sub(r"\s+", "", t)
    # 不等式双边形式 a < x < b 或 a \le x \le b
    if re.match(r"^.+<\s*x\s*<.+$", t) or re.match(r"^.+≤\s*x\s*≤.+$", t) or re.match(r"^.+\\le\s*x\s*\\le.+$", t):
        return True
    # 单边组合：x > a , x < b
    if (re.search(r"x\s*[<>]", t) or re.search(r"x\s*(≤|>=|\\le|\\ge)", t)) and re.search(r"[<>]\s*x|(≤|>=|\\le|\\ge)\s*x", t):
        return True
    # 括号区间形式：仅接受圆括号开区间 (a,b) 或半开 (a,b], [a,b)
    # 根据你的要求，只接受开区间 ()，半开与闭区间都视为非匹配，这里检测到也返回 True 让后续比较去判定开闭
    if re.match(r"^\s*\(\s*[^,]+\s*,\s*[^,]+\s*\)\s*$", t) or re.match(r"^\s*\(\s*[^,]+\s*,\s*[^,]+\s*\]\s*$", t) or re.match(r"^\s*\[\s*[^,]+\s*,\s*[^,]+\s*\)\s*$", t):
        return True
    # 集合成员形式：x \in (a,b) 或 x ∈ (a,b)（半开/闭也允许检测，匹配阶段再拒绝）
    if (
        re.match(r"^\s*[A-Za-z]\s*(\\in|∈)\s*\(\s*[^,]+\s*,\s*[^,]+\s*\)\s*$", t) or
        re.match(r"^\s*[A-Za-z]\s*(\\in|∈)\s*\(\s*[^,]+\s*,\s*[^,]+\s*\]\s*$", t) or
        re.match(r"^\s*[A-Za-z]\s*(\\in|∈)\s*\[\s*[^,]+\s*,\s*[^,]+\s*\)\s*$", t) or
        re.match(r"^\s*[A-Za-z]\s*(\\in|∈)\s*\[\s*[^,]+\s*,\s*[^,]+\s*\]\s*$", t)
    ):
        return True
    return False


def _parse_interval(text: str):
    """
    将区间文本解析为标准形式：返回 (left, right, left_open, right_open)
    - 不等式形式 a < x < b or a \le x \le b
    - 括号形式 (a,b), [a,b], (a,b], [a,b)
    """
    t = re.sub(r"\s+", "", text.strip())
    # 括号形式或集合成员形式
    m = re.match(r"^\s*([\[(])\s*([^,]+)\s*,\s*([^,]+)\s*([\])])\s*$", t)
    if m:
        left_br, left, right, right_br = m.groups()
        return left, right, left_br == '(', right_br == ')'
    # 集合成员形式：x \in (a,b) 或 x ∈ (a,b)
    m = re.match(r"^\s*[A-Za-z]\s*(\\in|∈)\s*([\[(])\s*([^,]+)\s*,\s*([^,]+)\s*([\])])\s*$", t)
    if m:
        _, left_br, left, right, right_br = m.groups()
        return left, right, left_br == '(', right_br == ')'
    # 不等式双边形式
    m = re.match(r"^\s*(.+?)\s*<\s*x\s*<\s*(.+?)\s*$", t)
    if m:
        left, right = m.groups()
        return left, right, True, True
    m = re.match(r"^\s*(.+?)\s*(≤|\\le)\s*x\s*(≤|\\le)\s*(.+?)\s*$", t)
    if m:
        left, _, _, right = m.groups()
        return left, right, False, False
    # 混合不等式：a < x ≤ b
    m = re.match(r"^\s*(.+?)\s*<\s*x\s*(≤|\\le)\s*(.+?)\s*$", t)
    if m:
        left, _, right = m.groups()
        return left, right, True, False
    # 混合不等式：a ≤ x < b
    m = re.match(r"^\s*(.+?)\s*(≤|\\le)\s*x\s*<\s*(.+?)\s*$", t)
    if m:
        left, _, right = m.groups()
        return left, right, False, True
    # 其他组合：x > a, x < b 或 a < x, x < b
    # 统一解析到边界并推断开闭
    left = None; right = None; left_open = None; right_open = None
    # x > a 或 x >= a
    m = re.search(r"x\s*(>|>=|\\ge)\s*(.+)", t)
    if m:
        op, val = m.groups()
        left = val; left_open = (op == '>' or op == '\\ge') and (op == '>')
        # Note: 对 \\ge 处理为闭区间，> 为开区间
        if op == '>': left_open = True
        elif op in ('>=', '\\ge'): left_open = False
    # x < b 或 x <= b
    m = re.search(r"x\s*(<|<=|\\le)\s*(.+)", t)
    if m:
        op, val = m.groups()
        right = val; right_open = (op == '<')
        if op in ('<=', '\\le'): right_open = False
    if left is not None or right is not None:
        return left or '-oo', right or 'oo', left_open if left_open is not None else True, right_open if right_open is not None else True
    return None


def _match_intervals(student_text: str, standard_text: str) -> bool:
    """
    比较两个区间是否等价。将边界表达式用 sympy 解析并比较，同时比较开闭。
    支持左右边界调换的等价（如 (a,b) 与 a<x<b）。
    """
    try:
        from sympy import simplify
        s = _parse_interval(student_text)
        t = _parse_interval(standard_text)
        if not s or not t:
            return False
        s_left, s_right, s_l_open, s_r_open = s
        t_left, t_right, t_l_open, t_r_open = t
        # 解析分数与表达式
        s_left_e = latex_to_sympy_expr(latex_frac_to_python_expr(_normalize_math_expression(s_left)))
        s_right_e = latex_to_sympy_expr(latex_frac_to_python_expr(_normalize_math_expression(s_right)))
        t_left_e = latex_to_sympy_expr(latex_frac_to_python_expr(_normalize_math_expression(t_left)))
        t_right_e = latex_to_sympy_expr(latex_frac_to_python_expr(_normalize_math_expression(t_right)))
        if None in (s_left_e, s_right_e, t_left_e, t_right_e):
            return False
        # 严格等价：边界表达式相等且开闭标志一致
        if simplify(s_left_e - t_left_e) == 0 and simplify(s_right_e - t_right_e) == 0 and (s_l_open == t_l_open) and (s_r_open == t_r_open):
            return True
        # 宽松接受：标准是左右都开 (a,b)，学生是左开右闭 (a,b] 或对应不等式/集合写法
        if simplify(s_left_e - t_left_e) == 0 and simplify(s_right_e - t_right_e) == 0 and t_l_open and t_r_open and s_l_open and (not s_r_open):
            return True
        # 允许左右边界互换的等价（对应写法互换），严格等价：互换后开闭对应相等
        if simplify(s_left_e - t_right_e) == 0 and simplify(s_right_e - t_left_e) == 0 and (s_l_open == t_r_open) and (s_r_open == t_l_open):
            return True
        # 宽松接受（互换后）：标准左右都开，学生左开右闭
        if simplify(s_left_e - t_right_e) == 0 and simplify(s_right_e - t_left_e) == 0 and t_l_open and t_r_open and s_l_open and (not s_r_open):
            return True
        # 宽松接受（互换后）：标准左右都开，学生左开右闭
        if simplify(s_left_e - t_right_e) == 0 and simplify(s_right_e - t_left_e) == 0 and t_l_open and t_r_open and s_l_open and (not s_r_open):
            return True
        return False
    except Exception:
        return False