"""
图像处理模块
负责答题卡的预处理、几何校正、区域裁剪等功能
"""
import cv2
import numpy as np
from PIL import Image
from typing import List, Tuple, Dict, Any
import logging

from models import ExamPaper, Question

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ImageProcessor:
    """图像处理器"""
    
    def __init__(self):
        """初始化图像处理器"""
        self.processed_images = []
    
    def preprocess_image(self, image: Image.Image) -> Image.Image:
        """
        预处理图像：去噪、增强对比度等
        
        Args:
            image: PIL图像对象
            
        Returns:
            处理后的PIL图像对象
        """
        try:
            # 转换为OpenCV格式
            cv_image = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
            
            # 去噪
            denoised = cv2.fastNlMeansDenoising(cv_image)
            
            # 增强对比度
            lab = cv2.cvtColor(denoised, cv2.COLOR_BGR2LAB)
            l, a, b = cv2.split(lab)
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            l = clahe.apply(l)
            enhanced = cv2.merge([l, a, b])
            enhanced = cv2.cvtColor(enhanced, cv2.COLOR_LAB2BGR)
            
            # 转换回PIL格式
            result = Image.fromarray(cv2.cvtColor(enhanced, cv2.COLOR_BGR2RGB))
            
            logger.info("图像预处理完成")
            return result
            
        except Exception as e:
            logger.error(f"图像预处理失败: {e}")
            return image
    
    def correct_perspective(self, image: Image.Image) -> Image.Image:
        """
        透视校正（如果需要）
        
        Args:
            image: PIL图像对象
            
        Returns:
            校正后的PIL图像对象
        """
        # 这里可以添加透视校正的逻辑
        # 目前暂时返回原图
        return image
    
    def crop_question_area(self, image: Image.Image, coordinates: Dict[str, int]) -> Image.Image:
        """
        根据坐标裁剪题目区域
        
        Args:
            image: PIL图像对象
            coordinates: 裁剪坐标字典，包含x, y, width, height
            
        Returns:
            裁剪后的PIL图像对象
        """
        try:
            x = coordinates.get('x', 0)
            y = coordinates.get('y', 0)
            width = coordinates.get('width', 100)
            height = coordinates.get('height', 100)
            
            # 确保坐标在图像范围内
            img_width, img_height = image.size
            x = max(0, min(x, img_width))
            y = max(0, min(y, img_height))
            width = min(width, img_width - x)
            height = min(height, img_height - y)
            
            # 裁剪图像
            cropped = image.crop((x, y, x + width, y + height))
            
            logger.info(f"成功裁剪区域: ({x}, {y}, {width}, {height})")
            return cropped
            
        except Exception as e:
            logger.error(f"裁剪图像失败: {e}")
            # 返回一个默认的小图像
            return image.crop((0, 0, min(100, image.width), min(100, image.height)))
    
    def crop_answers_from_sheet(self, image: Image.Image, exam_paper: ExamPaper) -> List[Tuple[Question, Image.Image]]:
        """
        从答题卡中裁剪出所有题目的作答区域
        
        Args:
            image: 答题卡图像
            exam_paper: 试卷对象，包含题目和坐标信息
            
        Returns:
            包含题目对象和对应裁剪图像的列表
        """
        logger.info(f"开始处理试卷: {exam_paper.name}, 共 {len(exam_paper.questions)} 道题")
        
        # 预处理图像
        processed_image = self.preprocess_image(image)
        processed_image = self.correct_perspective(processed_image)
        
        results = []
        
        for question in exam_paper.questions:
            try:
                # 裁剪题目作答区域
                cropped_image = self.crop_question_area(processed_image, question.crop_coordinates)
                results.append((question, cropped_image))
                
                logger.info(f"题目 {question.id} 裁剪完成")
                
            except Exception as e:
                logger.error(f"处理题目 {question.id} 时出错: {e}")
                # 创建一个空白图像作为备用
                blank_image = Image.new('RGB', (100, 50), color='white')
                results.append((question, blank_image))
        
        logger.info(f"图像裁剪完成，共处理 {len(results)} 道题")
        return results
    
    def enhance_text_region(self, image: Image.Image) -> Image.Image:
        """
        增强文字区域的可读性
        
        Args:
            image: 题目作答区域图像
            
        Returns:
            增强后的图像
        """
        try:
            # 转换为OpenCV格式
            cv_image = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2GRAY)
            
            # 自适应阈值二值化
            binary = cv2.adaptiveThreshold(
                cv_image, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
            )
            
            # 形态学操作去除噪点
            kernel = np.ones((2, 2), np.uint8)
            cleaned = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
            
            # 转换回PIL格式（转为RGB）
            result = Image.fromarray(cv2.cvtColor(cleaned, cv2.COLOR_GRAY2RGB))
            
            return result
            
        except Exception as e:
            logger.error(f"文字区域增强失败: {e}")
            return image 