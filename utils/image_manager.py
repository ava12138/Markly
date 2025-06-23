"""
图片管理模块
负责管理和分配答题图片到相应的题目
"""

import logging
from pathlib import Path
from typing import List
from core.schemas import ExamPaper

logger = logging.getLogger(__name__)

class ImageManager:
    """图片管理类"""
    
    @staticmethod
    def get_image_files(answer_dir: Path) -> List[Path]:
        """
        获取答案目录中的所有图片文件
        
        Args:
            answer_dir: 答案图片目录路径
            
        Returns:
            list: 排序后的图片文件路径列表
        """
        if not answer_dir.is_dir():
            logger.warning(f"答案目录不存在: {answer_dir}")
            return []
        
        image_files = sorted([
            f for f in answer_dir.glob("*") 
            if f.suffix.lower() in ['.jpg', '.jpeg', '.png']
        ])
        
        logger.info(f"在 {answer_dir} 中找到 {len(image_files)} 张图片")
        return image_files
    
    @staticmethod
    def validate_image_count(exam_paper: ExamPaper, image_files: List[Path]) -> bool:
        """
        验证图片数量是否足够
        
        Args:
            exam_paper: 试卷对象
            image_files: 图片文件列表
            
        Returns:
            bool: 图片数量是否足够
        """
        sorted_questions = sorted(exam_paper.questions, key=lambda q: q.id)
        total_blanks = sum(q.num_blanks for q in sorted_questions)
        
        is_valid = len(image_files) >= total_blanks
        
        if not is_valid:
            logger.error(f"图片数量不足。试卷需要 {total_blanks} 张图片，但只找到了 {len(image_files)} 张")
        else:
            logger.info(f"图片数量验证通过: 需要 {total_blanks} 张，找到 {len(image_files)} 张")
        
        return is_valid
    
    @staticmethod
    def assign_images_to_question(question_id: int, exam_paper: ExamPaper, all_image_files: List[Path]) -> List[Path]:
        """
        为特定题目分配图片
        
        Args:
            question_id: 题目ID
            exam_paper: 试卷对象  
            all_image_files: 所有可用的图片文件列表
            
        Returns:
            list: 分配给该题目的图片文件路径列表
        """
        sorted_questions = sorted(exam_paper.questions, key=lambda q: q.id)
        
        # 找到当前题目在排序后列表中的索引
        current_question_index = None
        current_question = None
        for idx, q in enumerate(sorted_questions):
            if q.id == question_id:
                current_question_index = idx
                current_question = q
                break
        
        if current_question_index is None or current_question is None:
            logger.error(f"未找到题目 ID {question_id}")
            return []
        
        # 如果题目不需要图片，返回空列表
        if current_question.num_blanks <= 0:
            return []
        
        # 计算当前题目应该使用的图片范围
        start_index = sum(q.num_blanks for q in sorted_questions[:current_question_index])
        end_index = start_index + current_question.num_blanks
        
        # 检查图片范围是否有效
        if end_index > len(all_image_files):
            logger.error(f"题目 {question_id} 需要的图片超出可用范围")
            return []
        
        assigned_images = all_image_files[start_index:end_index]
        logger.info(f"为题目 {question_id} 分配了 {len(assigned_images)} 张图片")
        
        return assigned_images
    
    @staticmethod
    def check_answer_directory(answer_dir: Path) -> bool:
        """
        检查答案目录是否存在且不为空
        
        Args:
            answer_dir: 答案目录路径
            
        Returns:
            bool: 目录是否有效
        """
        if not answer_dir.is_dir():
            logger.error(f"答案目录不存在: {answer_dir}")
            return False
        
        if not any(answer_dir.iterdir()):
            logger.error(f"答案目录为空: {answer_dir}")
            return False
        
        return True 