import logging
from typing import List
from PIL import Image

from ...base import BaseOCRRecognizer
from .service import get_ocr_service

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class LocalRecognizer(BaseOCRRecognizer):
    """本地服务OCR识别器"""

    def __init__(self, **kwargs):
        self.service = get_ocr_service(**kwargs)

    def recognize(self, image: Image.Image, prompt: str) -> str:
        """通过本地OCR服务识别图像中的文本"""
        # 确保服务已启动（缓存的服务实例会自动管理）
        self.service.start_service()
        
        # 委托给服务进行识别
        return self.service.recognize(image, prompt)
    
    def recognize_batch(self, images: List[Image.Image], prompts: List[str], task_id: str = None) -> List[str]:
        """通过本地OCR服务批量识别图像中的文本"""
        # 确保服务已启动（缓存的服务实例会自动管理）
        self.service.start_service()
        
        # 委托给服务进行批量识别
        return self.service.recognize_batch(images, prompts, task_id=task_id) 
        