"""
使用兼容OpenAI的API进行OCR识别的具体实现。
"""
import os
import logging
from PIL import Image
import base64
from io import BytesIO
from openai import OpenAI
from dotenv import load_dotenv

from .base import BaseOCRRecognizer

# 加载环境变量以获取API配置
load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def _convert_image_to_base64(image: Image.Image, format="JPEG") -> str:
    """内部帮助函数：将Pillow Image对象转换为Base64数据URI"""
    if format == "JPEG" and image.mode in ('RGBA', 'P'):
        image = image.convert('RGB')
    
    buffered = BytesIO()
    image.save(buffered, format=format)
    img_str = base64.b64encode(buffered.getvalue()).decode()
    return f"data:image/{format.lower()};base64,{img_str}"

class APIRecognizer(BaseOCRRecognizer):
    """
    通过兼容OpenAI的API调用VLM模型进行OCR识别。
    """
    def __init__(self):
        # 与grader共享相同的API配置
        self.api_key = os.getenv("DASHSCOPE_API_KEY")
        self.base_url = os.getenv("API_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
        self.model_name = os.getenv("OCR_API_MODEL_NAME", "qwen-vl-plus")

        if not self.api_key:
            raise ValueError("OCR API配置不完整。请在.env文件中设置 DASHSCOPE_API_KEY。")
        
        self.client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        logger.info(f"API OCR识别器已初始化，使用模型: {self.model_name}")

    def recognize(self, image: Image.Image, prompt: str) -> str:
        """
        通过API对单个图像执行OCR识别。
        """
        try:
            image_base64 = _convert_image_to_base64(image)
            
            content = [
                {"type": "text", "text": prompt},
                {
                    "type": "image_url",
                    "image_url": {"url": image_base64}
                }
            ]
            
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[{"role": "user", "content": content}],
                temperature=0.7
            )
            
            result = response.choices[0].message.content.strip()
            
            # 对返回结果进行基本清理
            if not result or result.lower() == "null":
                return "未能识别出任何内容。"
                
            return result

        except Exception as e:
            logger.error(f"调用OCR API时出错: {e}", exc_info=True)
            return f"API请求失败: {e}" 