"""
Core Image Manager
负责提供与图片相关的核心业务逻辑。
"""

import logging
from pathlib import Path
from typing import List, Optional
from db import get_student_by_id, get_student_question_image, get_student_original_image

logger = logging.getLogger(__name__)

class ImageManager:
    """
    图片管理类 (Core 层)
    提供独立于网络和UI的核心图片逻辑。
    """

    @staticmethod
    def assign_image_to_question(exam_id: str, student_id: int, question_id: int, is_original: bool = False) -> Optional[Path]:
        """
        从数据库为特定学生和题目分配图片路径。
        
        此方法是核心业务逻辑的一部分，直接与数据库交互。
        
        Args:
            exam_id: 考试ID。
            student_id: 学生ID。
            question_id: 题目ID (必须与图片文件名中的题号匹配)。
            is_original: 是否返回原图片（密号_b.jpg），默认为False返回题号图片。
            
        Returns:
            单个图片文件的绝对路径，如果不存在则返回 None。
        """
        try:
            # 1. 根据 student_id 获取学生密号
            student_info = get_student_by_id(student_id)
            if not student_info:
                logger.warning(f"图片分配失败：在当前考试中未找到学生ID为 {student_id} 的信息。")
                return None
            secret_code = student_info['secret_code']

            # 2. 根据参数选择获取图片路径的方法
            if is_original:
                # 获取原图片（密号_b.jpg）
                image_path_str = get_student_original_image(
                    exam_id,
                    secret_code
                )
            else:
                # 获取题号图片（密号_题号.jpg）
                image_path_str = get_student_question_image(
                    exam_id,
                    secret_code,
                    question_id
                )
            
            logger.info(f"image_path_str: {image_path_str}")
            if not image_path_str:
                logger.debug(f"未找到考试='{exam_id}', 密号='{secret_code}' 对应的图片。")
                return None
            
            return Path(image_path_str)
            
        except Exception as e:
            logger.error(f"为题目分配图片时发生严重错误 (exam_id={exam_id}, q_id={question_id}): {e}", exc_info=True)
            return None 