"""
图片管理模块
负责从数据库获取图片信息以支持UI展示
"""

import logging
from pathlib import Path
from typing import List, Union, Optional, Dict
from PIL import Image

from core.db import get_exam_paper, list_students, list_images_for_question_by_student

logger = logging.getLogger(__name__)

class ImageManager:
    """图片管理类 (数据库驱动)"""

    @staticmethod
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

    @staticmethod
    def get_display_student(exam_id: str) -> Optional[Dict]:
        """
        获取用于UI展示的第一个学生信息。
        "第一个"是按 'id' 排序的第一个学生，以确保每次展示一致。
        
        Args:
            exam_id: 考试ID。
            
        Returns:
            包含学生信息的字典 (e.g., {'id': 1, 'secret_code': '...'}), 或 None.
        """
        try:
            students = list_students(exam_id=exam_id)
            if not students:
                logger.warning(f"考试 '{exam_id}' 未找到任何学生记录。")
                return None
            
            # 仓库层返回的列表可能已排序，但为确保确定性再次排序
            students.sort(key=lambda s: s['id'])
            student = students[0]
            logger.info(f"为UI展示选择的学生 (考试 '{exam_id}'): "
                        f"ID={student['id']}, 密号={student['secret_code']}")
            return student
        except Exception as e:
            logger.error(f"获取用于展示的学生时出错 (考试 '{exam_id}'): {e}", exc_info=True)
            return None

    @staticmethod
    def assign_images_to_question(exam_id: str, question_id: int, student_id: int) -> List[Path]:
        """
        从数据库为特定学生和题目分配图片路径。
        
        Args:
            exam_id: 考试ID。
            question_id: 题目ID (必须与图片文件名中的题号匹配)。
            student_id: 学生ID。
            
        Returns:
            分配给该题目的图片文件绝对路径列表。
        """
        try:
            exam_paper = get_exam_paper(exam_id=exam_id)
            if not exam_paper:
                logger.error(f"获取试卷信息失败: exam_id='{exam_id}'")
                return []
            if not exam_paper.img_root_path:
                logger.error(f"试卷 '{exam_id}' 未配置图片根目录 (img_root_path)。")
                return []
            
            img_root = Path(exam_paper.img_root_path).resolve()
            
            # 直接查找该题目的图片
            image_records = list_images_for_question_by_student(
                exam_id=exam_id,
                student_id=student_id,
                question_id=question_id
            )

            if image_records:
                image_paths = [img_root / img['img_path'] for img in image_records]
                existing_image_paths = []
                for p in image_paths:
                    if p.is_file():
                        existing_image_paths.append(p)
                    else:
                        logger.warning(f"图片文件在路径上不存在或不是文件，已跳过: {p}")
                
                existing_image_paths.sort()
                return existing_image_paths
            
            logger.debug(f"数据库查询：未找到考试='{exam_id}', 学生ID='{student_id}', 题目ID='{question_id}' 对应的图片。")
            return []
            
        except Exception as e:
            logger.error(f"为题目分配图片时发生严重错误 (exam_id={exam_id}, q_id={question_id}): {e}", exc_info=True)
            return []