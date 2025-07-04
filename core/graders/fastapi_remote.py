from __future__ import annotations
"""FastAPI 远程阅卷器
调用 GPU 服务器 FastAPI /grade 完成批量评分。
"""

import os
import logging
from typing import List, Tuple, Optional

import httpx
from core.schemas import Question
from .base import BaseGrader

logger = logging.getLogger(__name__)

class FastAPIRemoteGrader(BaseGrader):
    """调用远程 /grade 接口，返回 (question_id, score, rationale)。"""

    def __init__(self, base_url: Optional[str] = None, timeout: int = 120):
        self.base_url = base_url or os.getenv("REMOTE_API_BASE", "http://localhost:8000")
        self._client = httpx.Client(timeout=timeout)

    def grade_batch(self, questions: List[Question], answers: List[str]) -> List[Tuple[int, float, str]]:
        payload = {
            "exam_id": "tmp",
            "student_id": 0,
            "mode": "local",  # 让后端选择本地GPU模型
            "answers": [
                {"question_id": q.id, "answer_text": ans}
                for q, ans in zip(questions, answers)
            ],
        }
        url = f"{self.base_url.rstrip('/')}/grade/"
        try:
            resp = self._client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()["results"]
            return [(item["question_id"], item["score"], item.get("grader_comment", "")) for item in data]
        except Exception as exc:
            logger.error("远程阅卷调用失败: %s", exc, exc_info=True)
            # 回退为 0 分
            return [(q.id, 0.0, f"Remote grade error: {exc}") for q in questions] 