"""
定义OCR识别器的抽象基类
"""
from abc import ABC, abstractmethod
from PIL import Image

class BaseOCRRecognizer(ABC):
    """
    OCR识别器的抽象基类 (Abstract Base Class)。
    所有具体的OCR识别器都应继承此类并实现其方法。
    """

    @abstractmethod
    def recognize(self, image: Image.Image, prompt: str) -> str:
        """
        对单个图像执行OCR识别。

        Args:
            image (Image.Image): Pillow 图像对象。
            prompt (str): 指导模型进行识别的提示词。

        Returns:
            str: 识别出的文本内容。
        """
        pass    
