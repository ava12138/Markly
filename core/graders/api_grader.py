import os
import json
import logging
from typing import List, Dict, Any, Tuple
from openai import OpenAI
from dotenv import load_dotenv
import re
from utils.text_processor import extract_json_from_string, simple_answer_match
from schemas import Question
from .base import BaseGrader
from ..prompts import GraderPrompts

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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

    def grade_batch(self, questions: List[Question], student_answers: List[str], on_progress=None) -> List[Tuple[int, float, str]]:
        """
        目前API阅卷器逐一处理每道题。
        未来可优化为真正的批量请求（如果API支持）。
        """
        results = []
        total_questions = len(questions)
        for i, (question, answer) in enumerate(zip(questions, student_answers)):
            st_answer = student_answers[i]
            logger.info(f"正在阅卷题目 {question.id} ({i+1}/{total_questions})...")
            try:
                # 根据题目类型选择评分策略
                if question.question_type == "fill_blank":
                    # 填空题：使用正则匹配
                    score, rationale = self._grade_fill_blank(question, st_answer)
                else:
                    # 其他题型：使用大模型API
                    prompt = self._build_prompt(question, st_answer)
                    temperature = 0.2 if question.question_type == 'subjective' else 0.0
                    response_json = self._call_api(prompt, temperature)
                    score, rationale = self._parse_response(response_json, question.score)
                
                results.append((question.id, score, rationale))
            except Exception as e:
                logger.error(f"为题目 {question.id} 阅卷失败: {e}", exc_info=True)
                results.append((question.id, 0.0, f"阅卷失败: {e}"))
            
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

    def _grade_fill_blank(self, question: Question, student_answer: str) -> Tuple[float, str]:
        """
        填空题正则匹配评分
        """
        if not student_answer or not student_answer.strip():
            return 0.0, "学生未作答或答案为空"
        
        if not question.standard_answer or not question.standard_answer.strip():
            logger.warning(f"题目 {question.id} 没有标准答案，无法进行正则匹配评分")
            return 0.0, "题目缺少标准答案，无法评分"
        
        # 使用正则匹配
        is_match = simple_answer_match(
            student_answer=student_answer,
            standard_answer=question.standard_answer,
            question_id=question.id
        )
        
        if is_match:
            score = question.score
            rationale = f"[正则] 答案正确。学生答案与标准答案相符。"
        else:
            score = 0.0
            rationale = f"[正则] 答案错误。学生答案与标准答案不相符。"
        
        return score, rationale

    def _build_prompt(self, question: Question, student_answer: str) -> str:
        """构建结构化的阅卷提示词，委托给 GraderPrompts 类。"""
        return GraderPrompts.get_prompt(question, student_answer) 