import os
import json
import logging
from typing import List, Dict, Any, Tuple
from openai import OpenAI
from dotenv import load_dotenv
import re

from core.schemas import Question, GradingResult
from .base import BaseGrader
from ..prompts import GraderPrompts

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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
            
            # 在rationale字段值中修复反斜杠转义
            # 查找 "rationale": "..." 部分，注意处理可能的换行和转义字符
            pattern = r'"rationale":\s*"((?:[^"\\]|\\.)*)(?:"|\Z)'
            
            def fix_rationale(match):
                rationale_value = match.group(1)
                # 修复LaTeX公式中的反斜杠
                # 将 \x（其中x不是有效的JSON转义字符）替换为 \\x
                # JSON的有效转义字符: \\ \" \/ \b \f \n \r \t \uXXXX
                fixed_value = re.sub(r'\\(?![\\"/bfnrtu])', r'\\\\', rationale_value)
                return f'"rationale": "{fixed_value}"'
            
            fixed = re.sub(pattern, fix_rationale, fixed, flags=re.DOTALL)
            
            try:
                json.loads(fixed)
                logger.debug("JSON转义修复成功")
                return fixed
            except json.JSONDecodeError:
                logger.debug("JSON转义修复失败，返回原始字符串")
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
    
    # 所有策略都失败了
    logger.error(f"所有JSON解析策略都失败了")
    logger.error(f"原始文本前300字符: {repr(text[:300])}")
    raise json.JSONDecodeError(f"尝试了多种方式都无法解析JSON", text, 0)

class APIGrader(BaseGrader):
    """
    使用兼容OpenAI格式的API进行阅卷。
    完全遵循用户提供的 llm.py 规范。
    """
    def __init__(self):
        self.model_name = os.getenv("GRADE_MODEL_NAME", "deepseek-r1")
        api_key = os.getenv("DASHSCOPE_API_KEY")
        base_url = os.getenv("API_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
        
        if not api_key:
            raise ValueError("请在.env文件中设置阿里云百炼的API密钥 (DASHSCOPE_API_KEY)")
        
        if not base_url:
            raise ValueError("请在.env文件中设置API的基础URL (API_URL)")

        self.client = OpenAI(api_key=api_key, base_url=base_url)
        logger.info(f"API阅卷器初始化完成，使用模型: {self.model_name} at {base_url}")

    def grade_batch(self, questions: List[Question], student_answers: List[str], on_progress=None) -> List[GradingResult]:
        """
        目前API阅卷器逐一处理每道题。
        未来可优化为真正的批量请求（如果API支持）。
        """
        results = []
        total_questions = len(questions)
        for i, (question, answer) in enumerate(zip(questions, student_answers)):
            st_answer = student_answers[i]
            logger.info(f"正在通过API阅卷题目 {question.id} ({i+1}/{total_questions})...")
            try:
                prompt = self._build_prompt(question, st_answer)
                
                #
                # Set temperature based on question type for more consistent results
                temperature = 0.2 if question.question_type == 'subjective' else 0.0

                response_json = self._call_api(prompt, temperature)
                score, rationale = self._parse_response(response_json, question.score)
                
                results.append(GradingResult(
                    question_id=question.id,
                    student_answer=st_answer,
                    score=score,
                    max_score=question.score,
                    rationale=rationale
                ))
            except Exception as e:
                logger.error(f"为题目 {question.id} API阅卷失败: {e}", exc_info=True)
                results.append(GradingResult(
                    question_id=question.id,
                    student_answer=st_answer,
                    score=0.0,
                    max_score=question.score,
                    rationale=f"阅卷失败: {e}"
                ))
            
            # Update progress
            if on_progress:
                progress_percentage = (i + 1) / total_questions
                on_progress(progress_percentage, f"已完成 {i+1}/{total_questions} 题")
                
        return results

    def _call_api(self, prompt: str, temperature: float) -> Dict[str, Any]:
        """调用大模型API"""
        try:
            logger.info(f"发送API请求到模型: {self.model_name}")
            logger.debug(f"请求内容长度: {len(prompt)} 字符")
            
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
            )
            
            content = response.choices[0].message.content
            logger.info(f"API响应成功，内容长度: {len(content)} 字符")
            
            # 记录完整的API响应内容（用于调试）
            logger.info(f"API响应完整内容: {content}")
            
            try:
                result_json = extract_json_from_string(content)
                logger.info(f"JSON解析成功: {result_json}")
                return result_json
            except json.JSONDecodeError as json_error:
                logger.error(f"JSON解析失败: {json_error}")
                logger.error(f"API返回的完整内容长度: {len(content)}")
                logger.error(f"API返回的完整内容: {repr(content)}")  # 使用repr显示转义字符
                
                # 尝试分析为什么解析失败
                if "```json" in content and "```" in content:
                    json_blocks = re.findall(r"```json\s*(.*?)\s*```", content, re.DOTALL)
                    logger.error(f"找到 {len(json_blocks)} 个JSON代码块")
                    for i, block in enumerate(json_blocks):
                        logger.error(f"JSON代码块 {i+1}: {repr(block)}")
                
                raise ValueError(f"API响应不是有效的JSON格式。\n"
                               f"解析错误: {json_error}\n"
                               f"API响应内容长度: {len(content)}\n"
                               f"API响应内容: {content}\n"
                               f"请检查API服务状态和请求。")
                
        except Exception as api_error:
            if "JSON" in str(api_error):
                # 重新抛出JSON相关错误
                raise
            else:
                # API调用本身的错误
                logger.error(f"API调用失败: {api_error}")
                raise ValueError(f"API调用失败: {api_error}\n"
                               f"请检查网络连接、API密钥和服务状态。")

    def _parse_response(self, response_json: Dict[str, Any], max_score: float) -> Tuple[float, str]:
        """从JSON响应中解析分数和理由"""
        score = float(response_json.get("score", 0.0))
        rationale = response_json.get("rationale", "未提供评分理由。")
        # 验证分数范围
        score = max(0.0, min(score, max_score))
        return score, rationale

    def _build_prompt(self, question: Question, student_answer: str) -> str:
        """构建结构化的阅卷提示词，委托给 GraderPrompts 类。"""
        return GraderPrompts.get_prompt(question, student_answer) 