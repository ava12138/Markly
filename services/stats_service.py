"""统计与概览业务逻辑服务层
负责系统统计、试卷统计、分数区间明细等业务逻辑，与UI层解耦
"""
from __future__ import annotations
from typing import Dict, Any
import logging
from services.api_client import api_client

logger = logging.getLogger(__name__)

class StatsService:
    """统计与概览业务逻辑服务"""

    @staticmethod
    def get_system_overview() -> Dict[str, Any]:
        """获取系统概览统计"""
        try:
            return api_client.get_system_overview()
        except Exception as e:
            logger.error(f"获取系统概览失败: {e}")
            raise

    @staticmethod
    def get_dashboard_overview_stats() -> Dict[str, Any]:
        """返回系统概览统计卡片和进度条所需的聚合数据"""
        overview_data = StatsService.get_system_overview()
        total_ocr_tasks = 0
        total_grading_tasks = 0
        completed_ocr_tasks = 0
        completed_grading_tasks = 0
        if overview_data.get("exams"):
            for exam in overview_data["exams"]:
                students_count = exam.get("total_students", 0)
                questions_count = exam.get("total_questions", 0)
                exam_ocr_tasks = students_count * questions_count
                total_ocr_tasks += exam_ocr_tasks
                total_grading_tasks += students_count
                ocr_progress = exam.get("ocr_progress", 0.0)
                grading_progress = exam.get("grading_progress", 0.0)
                completed_ocr_tasks += int(exam_ocr_tasks * ocr_progress)
                completed_grading_tasks += int(students_count * grading_progress)
        ocr_progress_ratio = (completed_ocr_tasks / total_ocr_tasks) if total_ocr_tasks > 0 else 0.0
        grading_progress_ratio = (completed_grading_tasks / total_grading_tasks) if total_grading_tasks > 0 else 0.0
        # 返回聚合后的数据，保留原始overview_data
        return {
            **overview_data,
            "total_ocr_tasks": total_ocr_tasks,
            "total_grading_tasks": total_grading_tasks,
            "completed_ocr_tasks": completed_ocr_tasks,
            "completed_grading_tasks": completed_grading_tasks,
            "overall_ocr_progress": ocr_progress_ratio,
            "overall_grading_progress": grading_progress_ratio,
        }

    @staticmethod
    def get_quick_stats() -> Dict[str, Any]:
        """返回快速统计所需的聚合数据"""
        overview_data = StatsService.get_system_overview()
        total_ocr_tasks = 0
        total_grading_tasks = 0
        completed_ocr_tasks = 0
        completed_grading_tasks = 0
        if overview_data.get("exams"):
            for exam in overview_data["exams"]:
                students_count = exam.get("total_students", 0)
                questions_count = exam.get("total_questions", 0)
                exam_ocr_tasks = students_count * questions_count
                total_ocr_tasks += exam_ocr_tasks
                total_grading_tasks += students_count
                ocr_progress = exam.get("ocr_progress", 0.0)
                grading_progress = exam.get("grading_progress", 0.0)
                completed_ocr_tasks += int(exam_ocr_tasks * ocr_progress)
                completed_grading_tasks += int(students_count * grading_progress)
        total_tasks = total_ocr_tasks + total_grading_tasks
        completed_tasks = completed_ocr_tasks + completed_grading_tasks
        completion_rate = (completed_tasks / total_tasks) if total_tasks > 0 else 0.0
        return {
            "total_ocr_tasks": total_ocr_tasks,
            "total_grading_tasks": total_grading_tasks,
            "completed_ocr_tasks": completed_ocr_tasks,
            "completed_grading_tasks": completed_grading_tasks,
            "completion_rate": completion_rate,
            "overview_data": overview_data,
        }

    @staticmethod
    def get_exam_stats(exam_id: str) -> Dict[str, Any]:
        """获取试卷统计信息"""
        try:
            return api_client.get_exam_stats(exam_id)
        except Exception as e:
            logger.error(f"获取试卷统计信息失败: {e}")
            raise

    @staticmethod
    def get_students_by_score_range(exam_id: str, min_score: float, max_score: float, offset: int = 0, limit: int = 20) -> Dict[str, Any]:
        """获取分数区间学生明细，支持分页"""
        try:
            return api_client.get_students_by_score_range(exam_id, min_score, max_score, offset, limit)
        except Exception as e:
            logger.error(f"获取分数区间学生明细失败: {e}")
            raise

    @staticmethod
    def clear_by_question_and_score(exam_id: str, question_id: int, score: float, clear_recognition: bool = False) -> Dict[str, Any]:
        """按题号与分数清理评分/识别结果的封装"""
        try:
            return api_client.clear_by_question_and_score(exam_id, question_id, score, clear_recognition)
        except Exception as e:
            logger.error(f"按题号与分数清理失败: exam_id={exam_id}, question_id={question_id}, score={score}, clear_recognition={clear_recognition}, err={e}")
            raise