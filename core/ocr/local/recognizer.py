import logging
from PIL import Image

from ..base import BaseOCRRecognizer
from .service import get_ocr_service

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class LocalRecognizer(BaseOCRRecognizer):
    """
    使用【进程隔离的】本地OCR服务进行识别。
    此类作为客户端，将任务委托给后台的OCRService。
    """
    def __init__(self, **kwargs):
        """
        初始化识别器，并获取对后台OCR服务的引用。
        """
        logger.info("初始化LocalRecognizer，准备连接到OCR服务...")
        self.service = get_ocr_service(**kwargs)
        logger.info("成功连接到OCR服务。")

    def recognize(self, image: Image.Image, prompt: str) -> str:
        """
        通过后台服务对单个图像执行OCR识别。
        """
        if not self.service:
            err_msg = "错误：OCR服务未被成功初始化，无法进行识别。"
            logger.error(err_msg)
            return err_msg

        try:
            logger.info("准备通过服务提请OCR识别请求...")
            result = self.service.recognize(image, prompt)
            logger.info("从服务获得OCR识别结果。")
            return result

        except Exception as e:
            logger.error(f"通过OCR服务进行识别时出错: {e}", exc_info=True)
            return f"识别过程中发生错误: {e}" 