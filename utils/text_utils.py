import re
import json
from typing import Dict, Any, List, Tuple
import logging
from schemas import Question

logger = logging.getLogger(__name__)

def calculate_dynamic_thresholds(questions: List[Question]) -> Tuple[float, Dict[int, float]]:
    """
    基于试卷题目信息动态计算对比阈值
    
    Args:
        questions: 题目列表
        
    Returns:
        (total_threshold, item_thresholds): 总分阈值和逐题阈值字典
    """
    if not questions:
        return 3.0, {}  # 默认值
    
    # 计算主观题数量
    subjective_count = sum(1 for q in questions if q.question_type == "subjective")
    
    # 1. 总分阈值：主观题数量 × 1分
    total_threshold = subjective_count * 1.0
    
    # 2. 逐题阈值计算
    item_thresholds = {}
    for question in questions:
        question_id = question.id
        question_type = question.question_type
        
        if question_type == "fill_blank":
            # 填空题：不允许误差
            threshold = 0.0
        elif question_type == "subjective":
            # 主观题：允许1分误差
            threshold = 1.0
        else:
            # 其他题型：默认1分误差
            threshold = 1.0
        
        item_thresholds[question_id] = threshold
    
    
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
                    # 将所有反斜杠都转义（除了已经是双反斜杠的）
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
    # 先去除LaTeX题号格式，如 $^{13}$.、^{13}.、$13$.
    cleaned = re.sub(r'^(\$)?\^?\{?' + str(question_id) + r'\}?\$?\.?\s*', '', cleaned)
    # 修正：去除如 14. 0 这样的题号前缀，点/顿号/句号都支持
    cleaned = re.sub(r'^\^?\{?' + str(question_id) + r'\}?[\.、。]?\s*', '', cleaned)
    # 移除复杂的题目前缀格式，包括：
    question_patterns = [
        rf"^[一二三四五六七八九十]+、[^0-9]*{question_id}[\.、。]\s*",
        rf"^{question_id}[\.、。|]\s*",  # 增加对 | 分隔符的支持
        rf"^l{question_id}[\.、。]\s*", 
        rf"^\({question_id}\)\s*",
        rf"^\[{question_id}\]\s*",
        rf"^{question_id}\)\s*",
        rf"^{question_id}\]\s*",
    ]
    for pattern in question_patterns:
        cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE)
    # 只去除首尾的$符号，不破坏中间内容
    if cleaned.startswith('$') and cleaned.endswith('$'):
        cleaned = cleaned[1:-1]
    # 去除 \boxed{} 命令，只保留内部内容
    cleaned = re.sub(r'\\boxed\{([^}]*)\}', r'\1', cleaned)
    # 只去除首尾的\(\)和\[\]包裹
    cleaned = re.sub(r'^\\?\(([^)]*)\\?\)?$', r'\1', cleaned)
    cleaned = re.sub(r'^\\?\[([^\]]*)\\?\]?$', r'\1', cleaned)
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
    s = strip_leading_question_number(ans.strip())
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
    """
    import re
    # 如果是纯数字，直接返回
    if re.fullmatch(r'-?\d+(\.\d+)?', expr_str.strip()):
        return expr_str.strip()
    # 先处理\frac{a}{b}后跟变量或括号的情况
    expr_str = re.sub(r'\\frac\{([^}]+)\}\{([^}]+)\}([a-zA-Z(])', r'((\1)/(\2))*\3', expr_str)
    # 再处理单独的\frac{a}{b}
    expr_str = re.sub(r'\\frac\{([^}]+)\}\{([^}]+)\}', r'((\1)/(\2))', expr_str)
    # 替换^为**
    expr_str = expr_str.replace('^', '**')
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
        left = left.rstrip('.,;:，。；：')
        right = right.rstrip('.,;:，。；：')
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

def simple_answer_match(student_answer: str, standard_answer: str, question_id: int) -> bool:
    """
    填空题简单答案匹配，支持数学表达式等价判断和一元一次方程斜截式等价判断。
    """
    if not student_answer or not standard_answer:
        return False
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
        right = right.rstrip('.,;:，。；：')
        left = left.rstrip('.,;:，。；：')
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
    # 3. 数学表达式等价判断
    try:
        from sympy import simplify
        expr1 = latex_to_sympy_expr(cleaned_student)
        expr2 = latex_to_sympy_expr(normalized_standard)
        if expr1 is not None and expr2 is not None:
            diff = simplify(expr1 - expr2)
            if diff == 0:
                return True
        diff_r = None
        if '=' in cleaned_student and '=' in normalized_standard:
            left1, right1 = map(str.strip, cleaned_student.split('=', 1))
            left2, right2 = map(str.strip, normalized_standard.split('=', 1))
            expr1_r = latex_to_sympy_expr(right1)
            expr2_r = latex_to_sympy_expr(right2)
            if expr1_r is not None and expr2_r is not None:
                diff_r = simplify(expr1_r - expr2_r)
                if diff_r == 0:
                    return True
            expr1_l = latex_to_sympy_expr(left1)
            expr2_l = latex_to_sympy_expr(left2)
            if expr1_l is not None and expr2_l is not None:
                diff_l = simplify(expr1_l - expr2_l)
                if diff_l == 0 and diff_r == 0:
                    return True
                if simplify(expr1_l - expr2_r) == 0 and simplify(expr1_r - expr2_l) == 0:
                    return True
    except Exception as e:
        pass
    return False