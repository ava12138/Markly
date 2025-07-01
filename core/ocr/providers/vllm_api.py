"""
vLLM API OCR提供商
支持通过vLLM服务部署的OCR模型，如NanoOCR等
"""

import os
import logging
import base64
from typing import Optional, List
from PIL import Image
from io import BytesIO
from openai import OpenAI
from dotenv import load_dotenv

from ..base import BaseOCRRecognizer

load_dotenv()
logger = logging.getLogger(__name__)

def encode_image_to_base64(image: Image.Image, format: str = "PNG") -> str:
    """
    将PIL Image对象编码为base64字符串
    
    Args:
        image: PIL Image对象
        format: 图像格式，默认PNG
        
    Returns:
        str: base64编码的图像数据
    """
    # 确保RGB模式以避免透明度问题
    if format.upper() == "JPEG" and image.mode in ('RGBA', 'P'):
        image = image.convert('RGB')
    elif format.upper() == "PNG" and image.mode == 'P':
        image = image.convert('RGBA')
    
    buffer = BytesIO()
    image.save(buffer, format=format)
    img_base64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
    return img_base64

class VLLMAPIRecognizer(BaseOCRRecognizer):
    """
    基于vLLM服务的OCR识别器
    
    使用vLLM部署的模型进行OCR识别，通过OpenAI兼容的API调用
    特别优化用于NanoOCR等先进的视觉语言模型
    
    优势：
    - 高性能：vLLM内置动态batching和并发管理
    - 资源共享：多客户端共享GPU资源，避免重复加载
    - 易扩展：支持多种模型和配置
    """
    
    def __init__(self, 
                 base_url: Optional[str] = None,
                 api_key: Optional[str] = None,
                 model_name: Optional[str] = None):
        """
        初始化vLLM OCR识别器
        
        Args:
            base_url: vLLM服务的基础URL
            api_key: API密钥（vLLM可能不需要，但为了兼容性保留）
            model_name: 模型名称
        """
        self.base_url = base_url or os.getenv("VLLM_OCR_BASE_URL", "http://localhost:8000/v1")
        self.api_key = api_key or os.getenv("VLLM_API_KEY", "123")  # vLLM默认不需要真实key
        self.model_name = model_name or os.getenv("VLLM_OCR_MODEL_NAME", "nanonets/Nanonets-OCR-s")
        
        # 初始化OpenAI客户端连接vLLM服务
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url
        )
        
        logger.info(f"vLLM OCR识别器初始化完成")
        logger.info(f"模型: {self.model_name}")
        logger.info(f"服务地址: {self.base_url}")
        
        # 验证连接
        self._verify_connection()
    
    def recognize(self, image: Image.Image, prompt: str = None) -> str:
        """
        使用vLLM OCR模型识别图像中的文本
        
        Args:
            image: 要识别的PIL Image对象
            prompt: 可选的自定义提示词，如果不提供则使用默认的NanoOCR提示词
            
        Returns:
            str: 识别出的文本内容
        """
        
        try:
            # 编码图像为base64
            img_base64 = encode_image_to_base64(image, format="PNG")
            
            # 使用默认的NanoOCR提示词如果没有提供自定义提示词
            if prompt is None:
                prompt = self._get_nanocr_prompt()
            
            # 构建消息内容 - 匹配本地transformers格式
            messages = [
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_base64}"}},
                    {"type": "text", "text": prompt}
                ]}
            ]
            
            # 调用vLLM API - 匹配本地调用参数
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                temperature=0.0,  # 确保一致性，匹配本地do_sample=False
                max_tokens=4096,  # 匹配本地max_new_tokens=4096
                top_p=1.0,       # 确保确定性输出
                frequency_penalty=0.0,
                presence_penalty=0.0
            )
            
            # 提取响应内容
            content = response.choices[0].message.content
            
            if not content or content.strip() == "":
                logger.warning("vLLM OCR返回空内容")
                return "未能识别出任何内容"
            
            logger.info(f"vLLM OCR识别成功，内容长度: {len(content)}")
            return content.strip()
            
        except Exception as e:
            logger.error(f"vLLM OCR识别失败: {e}", exc_info=True)
            return f"OCR识别失败: {str(e)}"
    
    def _get_nanocr_prompt(self) -> str:
        """
        获取专门用于NanoOCR的提示词
        
        Returns:
            str: NanoOCR优化的提示词
        """
        return (
            "Extract the text from the above document as if you were reading it naturally. "
            "Return the tables in html format. "
            "Return the equations in LaTeX representation. "
            "If there is an image in the document and image caption is not present, "
            "add a small description of the image inside the <img></img> tag; "
            "otherwise, add the image caption inside <img></img>. "
            "Watermarks should be wrapped in brackets. Ex: <watermark>OFFICIAL COPY</watermark>. "
            "Page numbers should be wrapped in brackets. Ex: <page_number>14</page_number> or <page_number>9/22</page_number>. "
            "Prefer using ☐ and ☑ for check boxes."
        )

    def _verify_connection(self) -> bool:
        """
        验证与vLLM服务的连接
        
        Returns:
            bool: 连接是否成功
        """
        try:
            # 尝试获取模型列表来验证连接
            models = self.client.models.list()
            logger.info(f"成功连接到vLLM服务，可用模型数量: {len(models.data)}")
            return True
        except Exception as e:
            logger.warning(f"连接vLLM服务失败: {e}")
            logger.warning("请确保vLLM服务正在运行并且配置正确")
            return False
    
    def batch_recognize(self, images: List[Image.Image], prompts: List[str] = None) -> List[str]:
        """
        批量识别多个图像
        
        注意：vLLM会自动处理并发和批处理，无需手动队列管理
        
        Args:
            images: 要识别的图像列表
            prompts: 可选的提示词列表，如果不提供则使用默认提示词
            
        Returns:
            list[str]: 识别结果列表
        """
        if prompts is None:
            prompts = [None] * len(images)
        elif len(prompts) != len(images):
            raise ValueError("提示词数量必须与图像数量相同")
        
        results = []
        for i, (image, prompt) in enumerate(zip(images, prompts)):
            logger.info(f"正在处理第 {i+1}/{len(images)} 张图像...")
            result = self.recognize(image, prompt)
            results.append(result)
        
        return results

def create_vllm_api_recognizer() -> VLLMAPIRecognizer:
    """
    创建vLLM API OCR识别器的工厂函数
    
    Returns:
        VLLMAPIRecognizer: 配置好的vLLM OCR识别器实例
    """
    return VLLMAPIRecognizer() 