"""
文本布局检测模块
使用 surya-ocr 模型实现文本行检测和裁剪功能。
"""
import logging
from typing import List
from PIL import Image
from functools import lru_cache

# 尝试导入 surya 库，如果失败则在日志中记录错误，并让上层调用者处理异常
try:
    from surya.detection import batch_text_detection
    from surya.model.detection.segformer import load_model, load_processor
except ImportError as e:
    logging.error("关键库 'surya-ocr' 未安装或导入失败。请通过 'pip install surya-ocr' 进行安装。")
    # 向上抛出异常，让调用者决定如何处理
    raise ImportError("surya-ocr 库不可用，无法进行布局检测。") from e


logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

@lru_cache(maxsize=1)
def get_layout_detection_model():
    """
    加载并缓存 surya 文本检测模型和处理器。
    使用 functools.lru_cache 替代 st.cache_resource，以移除对streamlit的依赖。
    """
    try:
        logger.info("正在加载布局检测模型 (surya-ocr)...")
        processor = load_processor()
        model = load_model()
        logger.info("布局检测模型加载成功并已缓存。")
        return model, processor
    except Exception as e:
        logger.error(f"布局检测模型加载失败: {e}", exc_info=True)
        # 向上抛出异常，而不是使用 st.error
        raise RuntimeError(f"关键错误：无法加载布局检测模型。错误：{e}") from e

class LayoutDetector:
    """
    文本布局检测器，用于从完整图片中检测、排序并裁剪出单行文本图片。
    """
    def __init__(self):
        self.model, self.processor = get_layout_detection_model()
        if not self.model or not self.processor:
            raise RuntimeError("布局检测模型未能成功初始化。")

    def detect_and_crop(self, image: Image.Image) -> List[Image.Image]:
        """
        检测图片中的所有文本行，并按阅读顺序裁剪成图片片段列表。

        Args:
            image (Image.Image): 待处理的PIL Image对象。

        Returns:
            List[Image.Image]: 一个包含所有单行文本图片（已按阅读顺序排序）的列表。
                               如果未检测到文本，则返回空列表。
        """
        if image.mode == 'RGBA':
            image = image.convert('RGB')

        try:
            # surya 的 batch_text_detection 需要一个图片列表
            predictions = batch_text_detection([image], self.model, self.processor)
            
            # 获取第一张（也是唯一一张）图片的所有检测框
            bboxes = predictions[0].bboxes

            if not bboxes:
                logger.warning("在图片中未检测到任何文本行。")
                return []

            # surya 返回的 bboxes 据称已经按阅读顺序排序
            # bboxes 是一个 (x_min, y_min, x_max, y_max) 的元组列表
            cropped_images = [image.crop(box) for box in bboxes]
            
            logger.info(f"成功检测并裁剪出 {len(cropped_images)} 个文本行。")
            return cropped_images

        except Exception as e:
            logger.error(f"布局检测过程中发生错误: {e}", exc_info=True)
            # 同样，向上抛出异常
            raise RuntimeError(f"布局检测失败: {e}") from e 