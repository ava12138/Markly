"""试卷与学生数据业务逻辑服务层
负责试卷、学生相关的数据获取与业务编排，与UI层解耦
"""
from __future__ import annotations
from typing import Dict, Any, List, Optional
import logging
from services.api_client import api_client

logger = logging.getLogger(__name__)

class ExamService:
    """试卷与学生数据业务逻辑服务"""

    @staticmethod
    def list_exams() -> List[Dict[str, Any]]:
        """获取试卷列表"""
        try:
            return api_client.list_exams()
        except Exception as e:
            logger.error(f"获取试卷列表失败: {e}")
            raise

    @staticmethod
    def get_exam_paper(exam_id: str) -> Dict[str, Any]:
        """获取试卷详细信息"""
        try:
            return api_client.get_exam_paper(exam_id)
        except Exception as e:
            logger.error(f"获取试卷信息失败: {e}")
            raise

    @staticmethod
    def list_students(exam_id: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """获取学生列表"""
        try:
            return api_client.list_students(exam_id, limit=limit)
        except Exception as e:
            logger.error(f"获取学生列表失败: {e}")
            raise

    @staticmethod
    def get_exam_info(exam_id: str) -> Dict[str, Any]:
        """获取试卷概要信息"""
        try:
            return api_client.get_exam_info(exam_id)
        except Exception as e:
            logger.error(f"异步获取试卷概要信息失败: {e}")
            raise

    @staticmethod
    def get_exam_detail(exam_id: str) -> Dict[str, Any]:
        """获取试卷详细信息（含题目等）"""
        try:
            return api_client.get_exam_detail(exam_id)
        except Exception as e:
            logger.error(f"异步获取试卷详细信息失败: {e}")
            raise

    @staticmethod
    def get_display_student(exam_id: str) -> Optional[Dict[str, Any]]:
        """获取展示用学生信息"""
        try:
            return api_client.get_display_student(exam_id)
        except Exception as e:
            logger.error(f"异步获取展示学生信息失败: {e}")
            raise

    @staticmethod
    def get_batch_operation_stats(exam_id: str) -> dict:
        """返回批量操作面板所需的学生数、题目数、总任务数"""
        exam_paper = ExamService.get_exam_paper(exam_id)
        students = ExamService.list_students(exam_id)
        questions = exam_paper.get('questions', []) if isinstance(exam_paper, dict) else getattr(exam_paper, 'questions', [])
        student_count = len(students)
        question_count = len(questions)
        total_tasks = student_count * question_count
        return {
            "student_count": student_count,
            "question_count": question_count,
            "total_tasks": total_tasks
        }