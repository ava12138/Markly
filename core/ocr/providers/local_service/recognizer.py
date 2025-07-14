import logging
from PIL import Image

from ...base import BaseOCRRecognizer
from .service import get_ocr_service

logging.basicConfig(level=logging.INFO)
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
        