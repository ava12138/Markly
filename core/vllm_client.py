"""
vLLM API 客户端
提供与vLLM服务器通信的接口，支持OCR和Grader模型的推理

使用方式：
    from core.vllm_client import VLLMClient

    client = VLLMClient(api_url="http://localhost:8000/v1")
    response = client.chat(
        messages=[{"role": "user", "content": "Hello!"}],
        model="qwen-grader"
    )
"""
import logging
import os
from typing import Any, Dict, List, Optional, Union

from dotenv import load_dotenv

load_dotenv()

try:
    import openai
except ImportError:
    openai = None

logger = logging.getLogger(__name__)


class VLLMClient:
    """
    vLLM API 客户端

    支持:
    - OpenAI-compatible chat completions API
    - 多模态输入（图片+文本）
    - Streaming 输出
    """

    def __init__(
        self,
        api_url: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout: int = 120,
        max_retries: int = 3,
    ):
        """
        初始化vLLM客户端

        Args:
            api_url: vLLM服务器地址，如 "http://localhost:8000/v1"
            api_key: API密钥（可选）
            timeout: 请求超时时间（秒）
            max_retries: 最大重试次数
        """
        if openai is None:
            raise RuntimeError("请安装 openai 库: pip install openai")

        self.api_url = api_url or os.getenv("VLLM_API_URL", "http://localhost:8000/v1")
        self.api_key = api_key or os.getenv("VLLM_API_KEY", "EMPTY")
        self.timeout = timeout
        self.max_retries = max_retries

        self._client = openai.OpenAI(
            base_url=self.api_url,
            api_key=self.api_key,
            timeout=self.timeout,
            max_retries=self.max_retries,
        )

        logger.info(f"VLLMClient 初始化完成，API URL: {self.api_url}")

    def chat(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        top_p: float = 0.8,
        stop: Optional[List[str]] = None,
        **kwargs,
    ) -> str:
        """
        发送聊天请求到vLLM

        Args:
            messages: 消息列表，格式如 [{"role": "user", "content": "..."}]
            model: 模型名称（如果为None，使用默认值）
            temperature: 采样温度
            max_tokens: 最大生成长度
            top_p: top-p采样参数
            stop: 停止词列表

        Returns:
            生成的文本内容
        """
        default_model = os.getenv("VLLM_DEFAULT_MODEL", "Qwen2.5-7B-Instruct")
        model = model or default_model

        try:
            response = self._client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                top_p=top_p,
                stop=stop,
                **kwargs,
            )
            return response.choices[0].message.content or ""
        except Exception as e:
            logger.error(f"vLLM chat 请求失败: {e}")
            raise

    def multimodal_chat(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        **kwargs,
    ) -> str:
        """
        发送多模态聊天请求（图片+文本）

        Args:
            messages: 消息列表，支持图片类型：
                [{"role": "user", "content": [
                    {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,..."}},
                    {"type": "text", "text": "请识别这张图片中的文字"}
                ]}]
            model: 模型名称
            temperature: 采样温度
            max_tokens: 最大生成长度

        Returns:
            生成的文本内容
        """
        default_model = os.getenv("VLLM_MULTIMODAL_MODEL", "Qwen2.5-VL-7B-Instruct")
        model = model or default_model

        return self.chat(
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )

    def is_available(self) -> bool:
        """
        检查vLLM服务是否可用

        Returns:
            True if service is available
        """
        try:
            self._client.models.list()
            return True
        except Exception as e:
            logger.warning(f"vLLM服务不可用: {e}")
            return False


_vllm_client: Optional[VLLMClient] = None


def get_vllm_client() -> VLLMClient:
    """
    获取全局vLLM客户端单例

    Returns:
        VLLMClient实例
    """
    global _vllm_client
    if _vllm_client is None:
        _vllm_client = VLLMClient()
    return _vllm_client


__all__ = ["VLLMClient", "get_vllm_client"]