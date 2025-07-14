"""图片处理工具模块
统一处理图片与base64之间的转换，避免重复实现
"""
from __future__ import annotations

import base64
from io import BytesIO
from PIL import Image
from typing import Union, Optional
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


def image_to_base64(image: Image.Image, format: str = "JPEG") -> str:
    """将PIL Image对象转换为Base64字符串（不含data URI前缀）
    
    Args:
        image: PIL Image对象
        format: 图片格式，默认JPEG
        
    Returns:
        str: base64编码的字符串（不含data URI前缀）
    """
    # 如果是JPEG格式且图片有透明通道，转换为RGB
    if format.upper() == "JPEG" and image.mode in ('RGBA', 'P'):
        image = image.convert('RGB')
    
    buffered = BytesIO()
    image.save(buffered, format=format)
    return base64.b64encode(buffered.getvalue()).decode()


def image_to_base64_uri(image: Image.Image, format: str = "JPEG") -> str:
    """将PIL Image对象转换为Base64数据URI
    
    Args:
        image: PIL Image对象
        format: 图片格式，默认JPEG
        
    Returns:
        str: 完整的data URI格式的base64字符串
    """
    base64_str = image_to_base64(image, format)
    return f"data:image/{format.lower()};base64,{base64_str}"


def bytes_to_base64(img_bytes: bytes) -> str:
    """将图片字节数据转换为Base64字符串
    
    Args:
        img_bytes: 图片的字节数据
        
    Returns:
        str: base64编码的字符串
    """
    return base64.b64encode(img_bytes).decode()


def base64_to_image(base64_str: str) -> Image.Image:
    """将Base64字符串转换为PIL Image对象
    
    Args:
        base64_str: base64编码的字符串或data URI
        
    Returns:
        Image.Image: PIL Image对象
    """
    # 如果是data URI格式，提取base64部分
    if base64_str.startswith("data:image"):
        base64_str = base64_str.split(',')[1]
    
    image_data = base64.b64decode(base64_str)
    return Image.open(BytesIO(image_data))


def base64_to_bytes(base64_str: str) -> bytes:
    """将Base64字符串转换为字节数据
    
    Args:
        base64_str: base64编码的字符串
        
    Returns:
        bytes: 图片的字节数据
    """
    return base64.b64decode(base64_str) 

def preprocess_image(image: Union[Image.Image, str, Path], max_size: int = 1024) -> Optional[Image.Image]:
    """
    预处理图片：调整尺寸以避免显存爆炸
    
    Args:
        image: PIL Image对象、图片路径字符串或Path对象
        max_size: 最大边长（像素）
    
    Returns:
        处理后的PIL Image对象，失败时返回None
    """
    try:
        # 如果传入的是路径，先打开图片
        if isinstance(image, (str, Path)):
            img = Image.open(image)
            logger.debug(f"正在预处理图片: {image}")
        else:
            img = image
        
        original_size = img.size
        
        # 计算缩放比例，保持宽高比
        if max(img.width, img.height) > max_size:
            ratio = max_size / max(img.width, img.height)
            new_width = int(img.width * ratio)
            new_height = int(img.height * ratio)
            img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
            logger.debug(f"图片已从 {original_size} 缩放至 {img.size}")
        else:
            logger.debug(f"图片尺寸 {original_size} 无需缩放")
        
        # 确保是RGB模式
        if img.mode != 'RGB':
            img = img.convert('RGB')
            logger.debug(f"图片已转换为RGB模式")
            
        return img
        
    except Exception as e:
        logger.error(f"图片预处理失败: {e}", exc_info=True)
        return None 