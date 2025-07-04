from __future__ import annotations

"""FastAPI 远程 OCR 识别器
向 GPU 服务器暴露的 FastAPI 服务发送 HTTP 请求完成识别。
"""

from typing import Optional
import os
import base64
import io
import logging

import httpx
from PIL import Image

from ..base import BaseOCRRecognizer

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT = 60  # 秒


def _image_to_base64(image: Image.Image, fmt: str = "PNG") -> str:
    """将 PIL Image 转为 base64 (不带 data: 前缀)。"""
    if fmt.upper() == "JPEG" and image.mode in {"RGBA", "P"}:
        image = image.convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format=fmt)
    return base64.b64encode(buffer.getvalue()).decode()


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
            self._client = httpx.Client(timeout=self.timeout)
        return self._client

    # ------------------------------
    # 公共接口
    # ------------------------------
    def recognize(self, image: Image.Image, prompt: str = "", **kwargs) -> str:  # noqa: D401
        """发送 POST multipart/form-data 到 /ocr。"""
        # FastAPI 后端期望字段：file, exam_id, student_id, question_id, mode, question_type
        # 这里只聚焦纯识别功能，不要求写库，所以 exam_id 等给默认占位值。
        img_b64 = _image_to_base64(image)
        data = {
            "exam_id": "tmp",
            "student_id": 0,
            "question_id": 0,
            "mode": "local",  # 让后端选择 GPU 本地识别器
            "question_type": kwargs.get("question_type", "subjective"),
            "image_b64": img_b64,
        }
        url = f"{self.base_url.rstrip('/')}/ocr/"
        try:
            resp = self._client_or_create().post(url, data=data)
            resp.raise_for_status()
            return resp.json().get("text", "")
        except Exception as exc:
            logger.error("远程 OCR 调用失败: %s", exc, exc_info=True)
            return f"[Remote OCR Error] {exc}" 