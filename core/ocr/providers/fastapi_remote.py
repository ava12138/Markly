from __future__ import annotations

"""FastAPI 远程 OCR 识别器
向 GPU 服务器暴露的 FastAPI 服务发送 HTTP 请求完成识别。
"""

from typing import Optional
import os
import logging

import httpx
from PIL import Image

from ..base import BaseOCRRecognizer

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT = int(os.getenv("REMOTE_OCR_TIMEOUT", "60"))


class FastAPIRemoteRecognizer(BaseOCRRecognizer):
    """调用远程 FastAPI `/ocr` 端点完成 OCR。"""

    def __init__(self, base_url: Optional[str] = None, timeout: int = _DEFAULT_TIMEOUT):
        self.base_url = (
            base_url
            or os.getenv("REMOTE_API_BASE")
            or os.getenv("FASTAPI_BASE")
            or "http://localhost:8088"
        )
        self.timeout = timeout
        self._client: Optional[httpx.Client] = None

    # ------------------------------
    # 内部工具
    # ------------------------------
    def _client_or_create(self) -> httpx.Client:
        if not self._client:
            self._client = httpx.Client(timeout=self.timeout, http2=True)
        return self._client

    # ------------------------------
    # 公共接口
    # ------------------------------
    def recognize(self, image: Image.Image, prompt: str = "", **kwargs) -> str:  # noqa: D401
        """保持接口兼容，但不再使用图片直传。建议使用 recognize_by_ids。"""
        raise NotImplementedError("FastAPIRemoteRecognizer 不支持图片直传，请使用 recognize_by_ids。")

    def recognize_by_ids(self, exam_id: str, student_id: int, question_id: int, *, question_type: str | None = None) -> str:
        url = f"{self.base_url.rstrip('/')}/ocr/by_ids"
        payload = {
            "exam_id": exam_id,
            "student_id": int(student_id),
            "question_id": int(question_id),
            "question_type": question_type,
        }
        try:
            resp = self._client_or_create().post(url, json=payload)
            resp.raise_for_status()
            body = resp.json()
            if isinstance(body, dict) and "data" in body:
                return body["data"].get("text", "")
            return ""
        except Exception as exc:
            logger.error("远程 OCR by_ids 失败: %s", exc, exc_info=True)
            return f"[Remote OCR Error] {exc}"

    def recognize_batch_by_exam(self, exam_id: str) -> list[dict]:
        url = f"{self.base_url.rstrip('/')}/ocr/batch_by_exam"
        payload = {"exam_id": exam_id}
        try:
            resp = self._client_or_create().post(url, json=payload)
            resp.raise_for_status()
            body = resp.json()
            data = body.get("data") if isinstance(body, dict) else None
            if isinstance(data, dict):
                return data.get("results", [])
            else:
                logger.warning("OCR batch_by_exam 返回非预期 data: %s", data)
                return []
        except Exception as exc:
            logger.error("远程 OCR batch_by_exam 失败: %s", exc, exc_info=True)
            return []
