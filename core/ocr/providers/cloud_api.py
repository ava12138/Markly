"""
云端API OCR提供商
支持阿里云、Azure等云端OCR服务
"""
import os
import logging
from PIL import Image
from openai import OpenAI
from dotenv import load_dotenv

from ..base import BaseOCRRecognizer
from utils.image_utils import image_to_base64_uri

# 加载环境变量以获取API配置
load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class CloudAPIRecognizer(BaseOCRRecognizer):
    """
    云端API OCR识别器
    
    支持多种云端OCR服务，如阿里云、Azure等
    通过OpenAI兼容的API进行调用
    """
    def __init__(self, provider: str = "dashscope"):
        """
        初始化云端API识别器
        
        Args:
            provider: 云端提供商，支持 "dashscope", "azure" 等
        """
        self.provider = provider
        
        if provider == "dashscope":
            self._init_dashscope()
        elif provider == "azure":
            self._init_azure()
        else:
            raise ValueError(f"不支持的云端提供商: {provider}")
        
        logger.info(f"云端API OCR识别器已初始化，提供商: {provider}, 模型: {self.model_name}")
    
    def _init_azure(self):
        """初始化Azure OpenAI配置"""
        # 为未来扩展保留
        self.api_key = os.getenv("AZURE_OPENAI_API_KEY")
        self.base_url = os.getenv("AZURE_OPENAI_ENDPOINT")
        self.model_name = os.getenv("AZURE_OCR_MODEL_NAME", "gpt-4-vision-preview")
        
        if not self.api_key or not self.base_url:
            raise ValueError("Azure OpenAI配置不完整。请设置相关环境变量。")
        
        self.client = OpenAI(api_key=self.api_key, base_url=self.base_url)

    def _init_dashscope(self):
        """初始化阿里云DashScope配置"""
        self.api_key = os.getenv("DASHSCOPE_API_KEY")
        self.base_url = os.getenv("API_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
        self.model_name = os.getenv("OCR_API_MODEL_NAME", "qwen-vl-plus")
        
        if not self.api_key:
            raise ValueError("DashScope API配置不完整。请在.env文件中设置 DASHSCOPE_API_KEY。")
        
        self.client = OpenAI(api_key=self.api_key, base_url=self.base_url)

    def recognize(self, image: Image.Image, prompt: str) -> str:
        """
        通过云端API对单个图像执行OCR识别
        
        Args:
            image: 要识别的PIL Image对象
            prompt: OCR识别提示词
            
        Returns:
            str: 识别出的文本内容
        """
        try:
            image_base64 = image_to_base64_uri(image)
            
            # 从prompt管理类获取system prompt
            from core.prompts import OcrPrompts
            system_prompt = OcrPrompts.get_system_prompt()

            content = [
                {"type": "text", "text": prompt},
                {
                    "type": "image_url",
                    "image_url": {"url": image_base64}
                }
            ]
            
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": content}
                ],
                temperature=0.0
            )
            
            result = response.choices[0].message.content.strip()
            
            # 对返回结果进行基本清理
            if not result or result.lower() == "null":
                return "未能识别出任何内容。"
                
            logger.info(f"云端API OCR识别成功，提供商: {self.provider}")
            return result

        except Exception as e:
            logger.error(f"调用云端OCR API时出错 (提供商: {self.provider}): {e}", exc_info=True)
            return f"API请求失败: {e}" 