"""
使用cURL命令调用模型服务进行阅卷的实现（模板）
"""
import logging
import subprocess
import json
from typing import List

from core.schemas import Question, GradingResult
from .base import BaseGrader

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class CurlGrader(BaseGrader):
    """
    通过执行cURL命令调用外部模型服务进行阅卷的实现。
    
    这是一个模板实现。您需要根据您的服务要求，构建正确的cURL命令。
    """
    def __init__(self, service_url: str = "http://localhost:8080/grade"):
        self.service_url = service_url
        logger.info(f"cURL阅卷器已初始化。服务地址: {self.service_url}")

    def grade_batch(
        self, 
        questions: List[Question], 
        student_answers: List[str]
    ) -> List[GradingResult]:
        """
        使用cURL命令对一批题目进行阅卷。
        """
        logger.warning("CurlGrader 的 grade_batch 方法尚未实现。")
        # 您需要在这里实现将问题和答案构建为payload，然后通过cURL发送的逻辑。
        # 这里的实现是一个简单的循环调用，未来可以优化为单个批量请求。
        results = []
        for q, ans in zip(questions, student_answers):
            try:
                # 1. 构建请求的payload
                payload = {
                    "question": q.dict(),
                    "student_answer": ans
                }
                
                # 2. 构建cURL命令
                #    注意：在生产环境中，要非常小心命令注入的风险。
                #    使用json.dumps可以有效防止一些问题。
                curl_command = [
                    "curl",
                    "-X", "POST",
                    "-H", "Content-Type: application/json",
                    "--data", json.dumps(payload),
                    self.service_url
                ]

                # 3. 执行命令
                # process = subprocess.run(curl_command, capture_output=True, text=True, check=True)
                # response_data = json.loads(process.stdout)

                # 4. 解析响应 (此部分为示例)
                # score = response_data.get("score", 0.0)
                # rationale = response_data.get("rationale", "cURL调用成功但未提供理由。")

                raise NotImplementedError("cURL调用的执行和解析部分尚未实现。")

            except subprocess.CalledProcessError as e:
                logger.error(f"cURL命令执行失败: {e.stderr}")
                rationale = f"cURL命令执行失败: {e.stderr}"
                score = 0.0
            except Exception as e:
                logger.error(f"处理题目 {q.id} 的cURL请求时出错: {e}")
                rationale = f"处理cURL请求时出错: {e}"
                score = 0.0

            results.append(GradingResult(
                question_id=q.id,
                student_answer=ans,
                score=0.0, # score
                max_score=q.score,
                rationale="错误：cURL阅卷功能尚未实现。" # rationale
            ))
            
        return results 