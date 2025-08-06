"""结果数据业务逻辑服务层
负责结果相关的数据获取与业务编排，与UI层解耦
"""
from __future__ import annotations
from typing import Dict, Any, List, Optional
import logging
from services.api_client import api_client

logger = logging.getLogger(__name__)

class ResultService:
    """结果数据业务逻辑服务"""

    @staticmethod
    def get_student_single_result(exam_id: str, student_id: int, question_id: int) -> Dict[str, Any]:
        """获取学生单题结果"""
        try:
            return api_client.get_student_single_result(exam_id, student_id, question_id)
        except Exception as e:
            logger.error(f"获取学生单题结果失败: {e}")
            raise
    
    @staticmethod
    def get_student_manual_score(exam_id: str, secret_code: str, question_id: int) -> Optional[float]:
        """获取学生人工评分"""
        try:
            return api_client.get_student_manual_score(exam_id, secret_code, question_id)
        except Exception as e:
            logger.error(f"获取学生人工分数失败: {e}")
            raise
    
    @staticmethod
    def assign_image(exam_id: str, student_id: int, question_id: int, is_original: bool = False) -> str:
        """分配图片路径"""
        try:
            return api_client.assign_image(exam_id, student_id, question_id, is_original)
        except Exception as e:
            logger.error(f"分配图片失败: {e}")
            raise
    
    @staticmethod
    def get_student_results(exam_id: str, student_id: int) -> List[Dict[str, Any]]:
        """获取学生所有题目结果"""
        try:
            return api_client.get_student_results(exam_id, student_id)
        except Exception as e:
            logger.error(f"获取学生结果失败: {e}")
            raise
    
    @staticmethod
    def get_student_info(student_id: int) -> Dict[str, Any]:
        """获取学生信息"""
        try:
            return api_client.get_student_info(student_id)
        except Exception as e:
            logger.error(f"获取学生信息失败: {e}")
            raise
    
    @staticmethod
    def get_exam_info(exam_id: str) -> Dict[str, Any]:
        """获取考试信息"""
        try:
            return api_client.get_exam_info(exam_id)
        except Exception as e:
            logger.error(f"获取考试信息失败: {e}")
            raise 