"""OCR识别业务逻辑服务层
负责OCR识别相关的业务逻辑处理，与UI层解耦
"""
from __future__ import annotations

import logging
from typing import Dict, Any, List, Optional
import time

from services.api_client import api_client

logger = logging.getLogger(__name__)


class RecognitionService:
    """OCR识别业务逻辑服务"""
    
    @staticmethod
    def trigger_batch_recognition(exam_id: str, mode: str, user_id: Optional[int] = None, question_id: Optional[int] = None) -> Dict[str, Any]:
        """
        触发批量OCR识别
        
        Args:
            exam_id: 考试ID
            mode: OCR识别模式
            user_id: 用户ID
            question_id: 题目ID筛选参数，如果提供则只处理该题目的未识别数据
        """
        try:
            return api_client.batch_ocr_recognition(exam_id=exam_id, mode=mode, user_id=user_id, question_id=question_id)
        except Exception as e:
            logger.error(f"批量OCR识别失败: {e}")
            raise
    
    @staticmethod
    def get_batch_progress(task_id: str) -> Dict[str, Any]:
        """获取批量OCR识别进度"""
        try:
            return api_client.get_batch_progress(task_id)
        except Exception as e:
            logger.error(f"获取批量OCR识别进度失败: {e}")
            raise
    
    @staticmethod
    def ocr_single_image(image_bytes: bytes, mode: str, question_type: Optional[str] = None) -> str:
        """单张图片OCR识别"""
        try:
            return api_client.ocr(image_bytes, mode=mode, question_type=question_type)
        except Exception as e:
            logger.error(f"单张图片OCR识别失败: {e}")
            raise
    
    @staticmethod
    def save_ocr_result(exam_id: str, student_id: int, question_id: int, text: str, user_id: Optional[int] = None) -> bool:
        """保存OCR识别结果"""
        try:
            api_client.upsert_ocr_result(exam_id, student_id, question_id, text, user_id)
            return True
        except Exception as e:
            logger.error(f"保存OCR结果失败: {e}")
            raise
    
    @staticmethod
    def record_ocr(exam_id: str, student_id: int, question_id: int, text: str, user_id: Optional[int] = None) -> bool:
        """记录OCR结果到数据库"""
        try:
            api_client.record_ocr(exam_id, student_id, question_id, text, user_id)
            return True
        except Exception as e:
            logger.error(f"记录OCR结果失败: {e}")
            raise
    
    @staticmethod
    def perform_ocr_for_student_question(exam_paper, student, question, ocr_mode, user_id=None):
        """
        对指定学生的指定题目进行OCR识别，底层调用 perform_ocr。
        返回识别文本。
        """
        try:
            from services.session_service import SessionManager
            # 获取图片路径
            image_path = api_client.assign_image(
                exam_id=exam_paper.id, student_id=student['id'], question_id=question.id
            )
            if not image_path:
                return None
            with open(image_path, "rb") as f:
                img_bytes = f.read()
            # perform_ocr 实际为 api_client.ocr
            text = api_client.ocr(img_bytes, mode=ocr_mode, question_type=question.question_type)
            # 保存识别结果
            api_client.upsert_ocr_result(exam_paper.id, student['id'], question.id, text, user_id)
            # 同步 session state
            SessionManager.set_ocr_text(student['id'], question.id, text)
            return text
        except Exception as e:
            logger.error(f"OCR识别失败: 学生{student['id']} 题目{question.id}: {e}")
            return None

    @staticmethod
    def perform_ocr_for_student_all_questions(exam_paper, student, ocr_mode, user_id=None):
        """
        对指定学生的所有题目进行OCR识别，底层循环调用 perform_ocr。
        返回每题的识别文本字典。
        """
        results = {}
        for question in exam_paper.questions:
            text = RecognitionService.perform_ocr_for_student_question(exam_paper, student, question, ocr_mode, user_id)
            results[question.id] = text
        return results
    
    @staticmethod
    def recognize_student_question_by_ids(exam_id: str, student_id: int, question_id: int) -> Dict[str, Any]:
        """
        通过ID对指定学生的指定题目进行OCR识别（调用后端新接口）。
        
        Args:
            exam_id (str): 考试ID
            student_id (int): 学生ID
            question_id (int): 题目ID
            
        Returns:
            Dict[str, Any]: 包含'text'和'image_url'的字典
        """
        try:
            return api_client.ocr_by_ids(exam_id, student_id, question_id)
        except Exception as e:
            logger.error(f"通过ID进行OCR识别失败: {e}", exc_info=True)
            raise
    