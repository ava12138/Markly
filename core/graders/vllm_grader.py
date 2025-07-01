"""
基于vLLM服务的智能阅卷实现
通过vLLM API调用大语言模型进行答案评分
"""

import os
import json
import logging
from typing import List, Dict, Any, Tuple, Optional
from openai import OpenAI
from dotenv import load_dotenv

from core.schemas import Question
from .base import BaseGrader
from ..prompts import GraderPrompts

load_dotenv()
logger = logging.getLogger(__name__)

class VLLMGrader(BaseGrader):
    """
    基于vLLM服务的智能阅卷器
    
    使用vLLM部署的大语言模型进行自动化答案评分
    支持各种类型的题目，包括选择题、填空题和主观题
    """
    
    def __init__(self, 
                 base_url: Optional[str] = None,
                 api_key: Optional[str] = None,
                 model_name: Optional[str] = None):
        """
        初始化vLLM阅卷器
        
        Args:
            base_url: vLLM服务的基础URL
            api_key: API密钥（vLLM可能不需要，但为了兼容性保留）
            model_name: 模型名称
        """
        self.base_url = base_url or os.getenv("VLLM_GRADER_BASE_URL", "http://localhost:8001/v1")
        self.api_key = api_key or os.getenv("VLLM_API_KEY", "123")  # vLLM默认不需要真实key
        self.model_name = model_name or os.getenv("VLLM_GRADER_MODEL_NAME", "deepseek-r1")
        
        # 初始化OpenAI客户端连接vLLM服务
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url
        )
        
        logger.info(f"vLLM阅卷器初始化完成")
        logger.info(f"模型: {self.model_name}")
        logger.info(f"服务地址: {self.base_url}")
        
        # 验证连接
        self._verify_connection()
    
    def _verify_connection(self) -> bool:
        """
        验证与vLLM服务的连接
        
        Returns:
            bool: 连接是否成功
        """
        try:
            # 尝试获取模型列表来验证连接
            models = self.client.models.list()
            logger.info(f"成功连接到vLLM阅卷服务，可用模型数量: {len(models.data)}")
            return True
        except Exception as e:
            logger.warning(f"连接vLLM阅卷服务失败: {e}")
            logger.warning("请确保vLLM阅卷服务正在运行并且配置正确")
            return False
    
    def grade_batch(self, questions: List[Question], student_answers: List[str], on_progress=None) -> List[Tuple[int, float, str]]:
        """
        批量阅卷
        
        Args:
            questions: 题目列表
            student_answers: 学生答案列表
            on_progress: 进度回调函数
            
        Returns:
            List[Tuple[int, float, str]]: 阅卷结果列表，每个元组包含(question_id, score, rationale)
        """
        results = []
        total_questions = len(questions)
        
        for i, (question, student_answer) in enumerate(zip(questions, student_answers)):
            logger.info(f"正在通过vLLM阅卷题目 {question.id} ({i+1}/{total_questions})...")
            
            try:
                # 构建提示词
                prompt = self._build_prompt(question, student_answer)
                
                # 根据题目类型设置温度参数
                temperature = 0.1 if question.question_type == 'subjective' else 0.0
                
                # 调用vLLM API
                response_json = self._call_vllm_api(prompt, temperature)
                
                # 解析响应
                score, rationale = self._parse_response(response_json, question.score)
                
                # 创建阅卷结果
                results.append((question.id, score, rationale))
                
                # 更新进度
                if on_progress:
                    progress = (i + 1) / total_questions
                    on_progress(progress, f"已完成题目 {i+1}/{total_questions}")
                
            except Exception as e:
                logger.error(f"题目 {question.id} vLLM阅卷失败: {e}", exc_info=True)
                
                # 创建错误结果
                results.append((question.id, 0.0, f"阅卷过程中发生错误: {str(e)}"))
        
        logger.info(f"vLLM批量阅卷完成，共处理 {len(results)} 道题目")
        return results
    
    def _call_vllm_api(self, prompt: str, temperature: float = 0.0) -> Dict[str, Any]:
        """
        调用vLLM API进行阅卷
        
        Args:
            prompt: 阅卷提示词
            temperature: 温度参数
            
        Returns:
            Dict[str, Any]: API响应的JSON数据
        """
        try:
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {
                        "role": "system", 
                        "content": "你是一个专业的阅卷老师，请严格按照要求对学生答案进行评分。"
                    },
                    {
                        "role": "user", 
                        "content": prompt
                    }
                ],
                temperature=temperature,
                max_tokens=2048,
                response_format={"type": "json_object"}  # 强制返回JSON格式
            )
            
            content = response.choices[0].message.content.strip()
            
            # 解析JSON响应
            try:
                return json.loads(content)
            except json.JSONDecodeError as e:
                logger.warning(f"vLLM返回内容不是有效JSON，尝试提取: {content[:200]}...")
                # 尝试从响应中提取JSON
                return self._extract_json_from_content(content)
                
        except Exception as e:
            logger.error(f"调用vLLM API失败: {e}", exc_info=True)
            raise
    
    def _extract_json_from_content(self, content: str) -> Dict[str, Any]:
        """
        从响应内容中提取JSON对象
        
        Args:
            content: 响应内容
            
        Returns:
            Dict[str, Any]: 提取的JSON数据
        """
        import re
        
        # 尝试找到JSON代码块
        json_pattern = r'```json\s*(.*?)\s*```'
        match = re.search(json_pattern, content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass
        
        # 尝试找到JSON对象
        brace_count = 0
        start_idx = -1
        for i, char in enumerate(content):
            if char == '{':
                if brace_count == 0:
                    start_idx = i
                brace_count += 1
            elif char == '}':
                brace_count -= 1
                if brace_count == 0 and start_idx != -1:
                    try:
                        return json.loads(content[start_idx:i+1])
                    except json.JSONDecodeError:
                        continue
        
        # 如果都失败了，返回默认结构
        logger.warning("无法从响应中提取有效JSON，返回默认结构")
        return {
            "score": 0.0,
            "rationale": f"解析响应失败。原始内容: {content[:500]}..."
        }
    
    def _parse_response(self, response_json: Dict[str, Any], max_score: float) -> Tuple[float, str]:
        """
        解析vLLM API响应
        
        Args:
            response_json: API响应的JSON数据
            max_score: 题目最高分
            
        Returns:
            Tuple[float, str]: (得分, 评分理由)
        """
        try:
            score = float(response_json.get("score", 0))
            rationale = response_json.get("rationale", "无评分理由")
            
            # 确保分数在合理范围内
            score = max(0.0, min(score, max_score))
            
            return score, rationale
            
        except (ValueError, TypeError) as e:
            logger.error(f"解析响应失败: {e}, 响应内容: {response_json}")
            return 0.0, f"解析评分结果失败: {str(e)}"
    
    def _build_prompt(self, question: Question, student_answer: str) -> str:
        """
        构建阅卷提示词
        
        Args:
            question: 题目对象
            student_answer: 学生答案
            
        Returns:
            str: 构建好的提示词
        """
        # 使用现有的GraderPrompts来构建提示词
        base_prompt = GraderPrompts.get_grading_prompt(
            question_type=question.question_type,
            question_content=question.content,
            correct_answer=question.answer,
            explanation=question.explanation,
            student_answer=student_answer,
            max_score=question.score
        )
        
        # 添加JSON格式要求
        json_format = '''
请严格按照以下JSON格式返回评分结果：
{
    "score": 具体分数(数字),
    "rationale": "详细的评分理由和分析"
}
'''
        
        return base_prompt + "\n\n" + json_format
    
    def grade_single(self, question: Question, student_answer: str) -> Tuple[int, float, str]:
        """
        单题阅卷
        
        Args:
            question: 题目对象
            student_answer: 学生答案
            
        Returns:
            Tuple[int, float, str]: 阅卷结果 (question_id, score, rationale)
        """
        return self.grade_batch([question], [student_answer])[0]

def create_vllm_grader() -> VLLMGrader:
    """
    创建vLLM阅卷器的工厂函数
    
    Returns:
        VLLMGrader: 配置好的vLLM阅卷器实例
    """
    return VLLMGrader() 