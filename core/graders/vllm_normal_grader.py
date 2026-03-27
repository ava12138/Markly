import logging
import os
import re
from typing import Any, Dict, Optional, Tuple

from dotenv import load_dotenv

from core.vllm_client import VLLMClient
from core.prompts import GraderPrompts
from schemas import Question, GradeResult
from utils.text_utils import extract_json_from_string

logger = logging.getLogger(__name__)

class VLLMNormalGrader:
    """使用vLLM部署的普通模型进行阅卷的实现。"""

    def __init__(self, vllm_api_url: Optional[str] = None):
        """
        初始化VLLM普通模型阅卷器
        
        Args:
            vllm_api_url: vLLM的API地址
        """
        load_dotenv()
        self.vllm_api_url = vllm_api_url or os.getenv("VLLM_API_URL", "http://localhost:8000/v1")
        self.client = VLLMClient(api_url=self.vllm_api_url)
        self.model = os.getenv("VLLM_DEFAULT_MODEL", "Qwen2.5-7B-Instruct")
        self.temperature = float(os.getenv("GRADE_TEMPERATURE", "0.7"))
        logger.info(f"VLLMNormalGrader 初始化完成，API URL: {self.vllm_api_url}, 模型: {self.model}")

    def grade(self, question: Question, student_answer: str, **kwargs) -> GradeResult:
        """
        对单道题目进行评分
        
        Args:
            question: 题目对象
            student_answer: 学生答案
            
        Returns:
            GradeResult 对象
        """
        try:
            # 构建prompt
            system_prompt = GraderPrompts.get_system_prompt()
            user_prompt = GraderPrompts.get_prompt(question, student_answer)
            
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]
            
            # 临时将temperature针对填空题设为0，主观题用设定值
            temp = self.temperature if question.question_type == 'subjective' else 0.0
            
            response_text = self.client.chat(
                messages=messages,
                model=self.model,
                temperature=temp,
                max_tokens=int(os.getenv("GRADE_MAX_NEW_TOKENS", "1024")),
            )
            
            score, rationale = self._parse_response(response_text, question.score)
            
            return GradeResult(
                exam_id=getattr(question, 'exam_id', ''),
                student_id=0,
                question_id=question.id,
                score=score,
                grader_comment=rationale,
            )
            
        except Exception as e:
            logger.error(f"VLLMNormalGrader 阅卷失败 (question_id={question.id}): {e}", exc_info=True)
            return GradeResult(
                exam_id=getattr(question, 'exam_id', ''),
                student_id=0,
                question_id=question.id,
                score=0.0,
                grader_comment=f"阅卷失败: {str(e)}",
            )

    def _parse_response(self, content: str, max_score: float) -> Tuple[float, str]:
        """
        解析模型返回的文本，提取分数和理由
        
        Args:
            content: 模型返回的文本内容
            max_score: 题目满分
            
        Returns:
            (分数, 理由)
        """
        try:
            result_json = extract_json_from_string(content)
            score = float(result_json.get("score", 0.0))
            rationale = result_json.get("rationale", "未提供评分理由。")
            score = max(0.0, min(score, float(max_score)))
            return score, rationale
        except Exception as e:
            logger.warning(f"JSON解析失败: {e}，尝试正则匹配。返回内容: {content}")
            
            score = 0.0
            rationale = content.strip() or "未提供评分理由。"
            
            # 尝试正则匹配
            score_match = re.search(r'"score"\s*:\s*([0-9]+(?:\.[0-9]+)?)', content)
            if score_match:
                score = float(score_match.group(1))
            else:
                # 更通用的分数提取
                patterns = [
                    r"(?:得分|分数)\s*[：:]\s*([0-9]+(?:\.[0-9]+)?)",
                    r"(?i)\bscore\s*[:=]\s*([0-9]+(?:\.[0-9]+)?)",
                ]
                for p in patterns:
                    m = re.search(p, content)
                    if m:
                        score = float(m.group(1))
                        break
                        
            rationale_match = re.search(r'"rationale"\s*:\s*"([^"]*)', content)
            if rationale_match:
                rationale = rationale_match.group(1)
                
            score = max(0.0, min(score, float(max_score)))
            return score, rationale
