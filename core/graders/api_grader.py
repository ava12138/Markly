import os
import json
import logging
from typing import List, Dict, Any, Tuple
from openai import OpenAI
from dotenv import load_dotenv
import re
from utils.text_utils import (
    extract_json_from_string, 
    simple_answer_match, 
    is_blank_answer, 
    clean_recognition_text_for_matching
)
from schemas import Question
from core.graders.base import BaseGrader
from core.prompts import GraderPrompts
import threading

load_dotenv()
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 全局中断标志
GRADING_INTERRUPTED = threading.Event()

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

    def grade_single(self, questions: List[Question], student_answers: List[str], on_progress=None, task_id: str = None) -> List[Tuple[int, float, str]]:
        """
        目前API阅卷器逐一处理每道题。
        未来可优化为真正的批量请求（如果API支持）。
        """
        import time
        
        # 开始计时和统计
        start_time = time.time()
        results = []
        total_questions = len(questions)
        success_count = 0
        failed_count = 0
        
        logger.info(f"开始API单题评分: 共 {total_questions} 道题")
        
        for i, (question, answer) in enumerate(zip(questions, student_answers)):
            st_answer = student_answers[i]
            logger.info(f"正在阅卷题目 {question.id} ({i+1}/{total_questions})...")
            try:
                # 根据题目类型选择评分策略
                if question.question_type == "fill_blank":
                    # 填空题：使用正则匹配
                    st_answer_cleaned = clean_recognition_text_for_matching(st_answer, question.id)
                    score, rationale = self._grade_fill_blank(question, st_answer_cleaned)
                else:
                    # 新增：先判断空答案
                    if is_blank_answer(st_answer):
                        score, rationale = 0.0, "学生未作答或答案为空"
                    else:
                        prompt = self._build_prompt(question, st_answer)
                        temperature = float(os.getenv("GRADE_TEMPERATURE", "0.7")) if question.question_type == 'subjective' else 0.0
                        response_json = self._call_api(prompt, temperature)
                        score, rationale = self._parse_response(response_json, question.score)
                
                results.append((question.id, score, rationale))
                success_count += 1
            except Exception as e:
                logger.error(f"为题目 {question.id} 阅卷失败: {e}", exc_info=True)
                results.append((question.id, 0.0, f"阅卷失败: {e}"))
                failed_count += 1
            
            # Update progress
            if on_progress:
                progress_percentage = (i + 1) / total_questions
                on_progress(progress_percentage, f"已完成 {i+1}/{total_questions} 题")
        
        # 计算总耗时并记录统计信息
        end_time = time.time()
        duration = end_time - start_time
        
        logger.info(f"API单题评分完成! 总计: {total_questions} 道题, 成功: {success_count}, 失败: {failed_count}, 耗时: {duration:.2f}秒")
                
        return results

    def grade_batch_concurrent(self, questions: List[Question], student_answers: List[str], on_progress=None, task_id: str = None) -> List[Tuple[int, float, str]]:
        """
        并发批量评分接口。对于同一题号的多个学生答案，自动使用多线程并发调用大模型API，极大提升批量阅卷效率。
        保证结果顺序与输入一致，异常自动捕获并返回0分。

        Args:
            questions: 题目对象列表（通常为同一题号的重复对象）
            student_answers: 学生答案列表
            on_progress: 进度回调（可选）
        Returns:
            List[Tuple[question_id, score, rationale]]
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed
        import os
        import time
        
        # 开始计时和统计
        start_time = time.time()
        total_questions = len(questions)
        success_count = 0
        failed_count = 0
        concurrency = int(os.getenv("GRADE_CONCURRENCY", 8))
        results = [None] * total_questions  # 预分配，保证顺序
        
        logger.info(f"开始API并发批量评分: 共 {total_questions} 道题, 并发数: {concurrency}")

        def score_one(idx: int, question: Question, st_answer: str):
            if GRADING_INTERRUPTED.is_set():
                logger.warning("阅卷任务被中断，提前退出。")
                return (idx, (question.id, 0.0, "任务被中断"), False)
            try:
                logger.info(f"[并发] 正在阅卷题目 {question.id} ({idx+1}/{total_questions})...")
                if question.question_type == "fill_blank":
                    st_answer_cleaned = clean_recognition_text_for_matching(st_answer, question.id)
                    score, rationale = self._grade_fill_blank(question, st_answer_cleaned)
                else:
                    if is_blank_answer(st_answer):
                        score, rationale = 0.0, "学生未作答或答案为空"
                        logger.info(f"分数{score}，理由{rationale}，学生答案{st_answer}为空。")
                    else:
                        prompt = self._build_prompt(question, st_answer)
                        temperature = float(os.getenv("GRADE_TEMPERATURE", "0.7")) if question.question_type == 'subjective' else 0.0
                        response_json = self._call_api(prompt, temperature)
                        score, rationale = self._parse_response(response_json, question.score)
                return (idx, (question.id, score, rationale), True)
            except Exception as e:
                logger.error(f"[并发] 为题目 {question.id} 阅卷失败: {e}", exc_info=True)
                return (idx, (question.id, 0.0, f"阅卷失败: {e}"), False)

        with ThreadPoolExecutor(max_workers=concurrency) as executor:
            future_to_idx = {
                executor.submit(score_one, i, q, a): i
                for i, (q, a) in enumerate(zip(questions, student_answers))
            }
            finished = 0
            for future in as_completed(future_to_idx):
                idx, result, success = future.result()
                results[idx] = result
                if success:
                    success_count += 1
                else:
                    failed_count += 1
                finished += 1
                if on_progress:
                    on_progress(finished / total_questions, f"已完成 {finished}/{total_questions} 题")

        # 计算总耗时并记录统计信息
        end_time = time.time()
        duration = end_time - start_time
        
        logger.info(f"API并发批量评分完成! 总计: {total_questions} 道题, 成功: {success_count}, 失败: {failed_count}, 耗时: {duration:.2f}秒, 并发数: {concurrency}")
        
        return results

    def _call_api(self, prompt: str, temperature: float) -> Dict[str, Any]:
        """调用大模型API"""
        try:
            logger.info(f"发送API请求到模型: {self.model_name}")
            logger.debug(f"请求内容长度: {len(prompt)} 字符")
            
            from core.prompts import GraderPrompts
            system_prompt = GraderPrompts.get_system_prompt()
            # 优先尝试启用严格JSON输出；若不被网关/模型支持则自动回退
            extra_kwargs = {}
            try_json_mode = os.getenv("GRADE_STRICT_JSON", "1") == "1"
            if try_json_mode:
                extra_kwargs["response_format"] = {"type": "json_object"}

            try:
                response = self.client.chat.completions.create(
                    model=self.model_name,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=temperature,
                    **extra_kwargs,
                )
            except Exception as e:
                if try_json_mode:
                    logger.warning(f"严格JSON输出模式不可用，回退到普通文本: {e}")
                    response = self.client.chat.completions.create(
                        model=self.model_name,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": prompt}
                        ],
                        temperature=temperature,
                    )
                else:
                    raise
            
            content = response.choices[0].message.content
            logger.info(f"API响应成功，内容长度: {len(content)} 字符")
            
            try:
                result_json = extract_json_from_string(content)
                logger.info("JSON解析成功")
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
        
        # 先清理学生答案，保证rationale展示的是干净内容
        cleaned_answer = clean_recognition_text_for_matching(student_answer, question.id)
        
        # 使用正则匹配（simple_answer_match内部也会再清理一次，但rationale展示用cleaned_answer）
        is_match = simple_answer_match(
            student_answer=student_answer,
            standard_answer=question.standard_answer,
            question_id=question.id
        )
        
        if is_match:
            score = question.score
            rationale = f"答案正确。学生答案{cleaned_answer}与标准答案相符。"
        else:
            score = 0.0
            rationale = f"答案错误。学生答案{cleaned_answer}与标准答案不相符。"
        logger.info(f"分数{score}，理由{rationale}")
        return score, rationale

    def _build_prompt(self, question: Question, student_answer: str) -> str:
        """构建结构化的阅卷提示词，委托给 GraderPrompts 类。"""
        prompt = GraderPrompts.get_prompt(question, student_answer)
        return prompt
