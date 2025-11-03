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

    @staticmethod
    def create_exam(exam_data: Dict[str, Any]) -> Dict[str, Any]:
        """创建试卷"""
        try:
            exam_paper = exam_data.get("exam_paper")
            img_root_path = exam_data.get("img_root_path")
            return api_client.create_exam(exam_paper, img_root_path)
        except Exception as e:
            logger.error(f"创建试卷失败: {e}")
            raise

    @staticmethod
    def update_question_answer(exam_id: str, question_id: int, answer: str, explanation: str = None) -> Dict[str, Any]:
        """
        更新指定题目的标准答案和解析
        
        Args:
            exam_id: 试卷ID
            question_id: 题目ID
            answer: 新的标准答案
            explanation: 新的解析内容（可选）
            
        Returns:
            更新结果
        """
        try:
            return api_client.update_question_answer(exam_id, question_id, answer, explanation)
        except Exception as e:
            logger.error(f"更新题目答案失败: {e}", exc_info=True)
            raise

    @staticmethod
    def batch_update_answers(exam_id: str, answers: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        批量更新试卷题目的标准答案和解析
        
        Args:
            exam_id: 试卷ID
            answers: 答案列表，每个包含question_id、answer和可选的explanation字段
            
        Returns:
            批量更新结果
        """
        try:
            return api_client.batch_update_answers(exam_id, answers)
        except Exception as e:
            logger.error(f"批量更新答案失败: {e}", exc_info=True)
            raise