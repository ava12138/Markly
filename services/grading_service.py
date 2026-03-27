"""批量评分业务逻辑服务层
负责批量评分相关的业务逻辑处理，与UI层解耦
"""
from __future__ import annotations
from typing import Dict, Any, Optional, Tuple
import logging
from services.api_client import api_client
import math
from .stats_service import StatsService

logger = logging.getLogger(__name__)

class GradingService:
    """批量评分业务逻辑服务"""

    @staticmethod
    def trigger_batch_grading(exam_id: str, mode: str = "api", user_id: Optional[int] = None, question_id: Optional[int] = None, use_multi_agent: bool = False) -> Dict[str, Any]:
        """
        触发批量评分
        
        Args:
            exam_id: 考试ID
            mode: 评分模式
            user_id: 用户ID
            question_id: 题目ID筛选参数，如果提供则只处理该题目的未评分数据
            use_multi_agent: 是否启用多智能体深度阅卷
        """
        try:
            return api_client.batch_grade(
                exam_id=exam_id,
                mode=mode,
                user_id=user_id,
                question_id=question_id,
                use_multi_agent=use_multi_agent
            )
        except Exception as e:
            logger.error(f"批量评分失败: {e}")
            raise


    @staticmethod
    def abort_batch_grading(exam_id: str, user_id: Optional[int] = None) -> Dict[str, Any]:
        """终止批量评分"""
        try:
            return api_client.abort_batch_grade(
                exam_id=exam_id,
                user_id=user_id
            )
        except Exception as e:
            logger.error(f"终止批量评分失败: {e}")
            raise

    @staticmethod
    def get_grading_status(exam_id: str) -> Dict[str, Any]:
        """获取阅卷统计信息"""
        try:
            return api_client.get_grading_status(exam_id)
        except Exception as e:
            logger.error(f"获取阅卷统计信息失败: {e}")
            raise



    @staticmethod
    def get_grading_status_stats(exam_id: str) -> dict:
        """返回阅卷统计、分数分布、题目难度、学生排名等聚合数据"""
        stats = GradingService.get_grading_status(exam_id)
        # 分数分布
        score_distribution = stats.get("score_distribution", [])
        # 字段重命名
        for item in score_distribution:
            item["人数"] = item.pop("count", 0)
            item["分数区间"] = item.pop("range", "")
            item["百分比"] = item.pop("percentage", 0)
        # 题目难度分级
        question_difficulty = stats.get("question_difficulty", [])
        for q in question_difficulty:
            avg_score = q.get("avg_score", 0)
            if avg_score < 60:
                q["难度等级"] = "困难"
            elif avg_score < 80:
                q["难度等级"] = "中等"
            else:
                q["难度等级"] = "简单"
        # 学生排名
        top_students = stats.get("top_students", [])
        for i, student in enumerate(top_students, 1):
            student["排名"] = i
        return {
            **stats,
            "score_distribution_grouped": score_distribution,
            "question_difficulty_grouped": question_difficulty,
            "top_students_ranked": top_students,
        }

    @staticmethod
    def get_score_range_detail(exam_id: str, score_range: str, page: int, page_size: int = 20) -> dict:
        """根据分数区间获取学生明细

        支持的分数区间格式：
        - "0": 表示仅0分
        - "min-max": 例如 "1-20"
        - 单一数字：例如 "85"，视为 [85, 85]

        Args:
            exam_id: 试卷ID
            score_range: 分数区间字符串
            page: 页码，从1开始
            page_size: 每页数量

        Returns:
            包含 total、students、page、total_pages、score_range 的字典
        """
        r = (score_range or "").strip()
        # 兼容多种区间表示，避免因 "0" 或异常格式导致解析失败
        if r == "0":
            min_score = max_score = 0.0
        elif "-" in r:
            left, right = [p.strip() for p in r.split("-", 1)]
            try:
                min_score = float(left)
                max_score = float(right)
            except ValueError:
                # 回退为单值解析
                try:
                    v = float(r)
                    min_score = max_score = v
                except Exception:
                    min_score = max_score = 0.0
        else:
            try:
                v = float(r)
                min_score = max_score = v
            except Exception:
                min_score = max_score = 0.0
        offset = (page - 1) * page_size
        result = StatsService.get_students_by_score_range(exam_id, min_score, max_score, offset, page_size)
        total = result.get('total', 0)
        students = result.get('students', [])
        total_pages = max(1, math.ceil(total / page_size))
        return {
            "total": total,
            "students": students,
            "page": page,
            "total_pages": total_pages,
            "score_range": score_range
        }

    @staticmethod
    def perform_grade_for_student_question(
        exam_paper, student, question, grader_mode, answer_text, user_id=None
    ):
        """
        对指定学生的指定题目进行AI阅卷，现在直接接收答案文本。
        返回评分结果。
        """
        try:
            if not answer_text or not answer_text.strip():
                logger.warning(f"学生 {student['id']} 题目 {question.id} 的答案文本为空，跳过阅卷。")
                return None
            
            # perform_grade 实际为 api_client.grade
            grade_items = api_client.grade(
                exam_id=exam_paper.id,
                answers=[{"question_id": question.id, "answer_text": answer_text}],
                mode=grader_mode
            )
            grade_item = grade_items[0] if grade_items else None
            
            if grade_item:
                api_client.record_grade(
                    exam_id=exam_paper.id,
                    student_id=student['id'],
                    question_id=question.id,
                    score=grade_item["score"],
                    grader_comment=grade_item.get("grader_comment"),
                    user_id=user_id
                )
                api_client.update_student_total_score(exam_paper.id, student['id'])
                
            return grade_item
        except Exception as e:
            logger.error(f"AI阅卷失败: 学生{student['id']} 题目{question.id}: {e}", exc_info=True)
            return None

    @staticmethod
    def update_ai_score(
        exam_id: str,
        student_id: int,
        question_id: int,
        new_score: float,
        user_id: Optional[int] = None,
        comment: Optional[str] = None
    ):
        """
        更新AI评分分数（只改分数，不覆盖原有评语，支持外部传入comment）
        """
        try:
            if comment is None:
                from services import ResultService
                result = ResultService.get_single_result_by_ids(exam_id, student_id, question_id)
                comment = result.get("grader_comment")
            api_client.record_grade(
                exam_id=exam_id,
                student_id=student_id,
                question_id=question_id,
                score=new_score,
                grader_comment=comment,
                user_id=user_id
            )
            api_client.update_student_total_score(exam_id, student_id)
            logger.info(f"成功更新学生{student_id}题目{question_id}的AI分数为{new_score}")
            return True
        except Exception as e:
            logger.error(f"更新AI分数失败: 学生{student_id} 题目{question_id}: {e}")
            raise

    @staticmethod
    def perform_batch_grade_for_student(exam_paper, student, answers_map: Dict[int, str], grader_mode, user_id=None):
        """
        对指定学生的所有题目进行批量AI阅卷（单次API调用）。
        返回每题的评分结果字典。
        """
        results = {}
        try:
            answers_to_grade = [
                {"question_id": q_id, "answer_text": text}
                for q_id, text in answers_map.items()
                if text and text.strip()
            ]

            if not answers_to_grade:
                logger.warning(f"学生 {student['id']} 没有需要批量阅卷的答案。")
                return {}

            grade_items = api_client.grade(
                exam_id=exam_paper.id,
                answers=answers_to_grade,
                mode=grader_mode
            )

            for item in grade_items:
                question_id = item['question_id']
                api_client.record_grade(
                    exam_id=exam_paper.id,
                    student_id=student['id'],
                    question_id=question_id,
                    score=item["score"],
                    grader_comment=item.get("grader_comment"),
                    user_id=user_id
                )
                results[question_id] = item

            if grade_items:
                api_client.update_student_total_score(exam_paper.id, student['id'])
            
            return results
            
        except Exception as e:
            logger.error(f"学生 {student['id']} 的批量AI阅卷失败: {e}", exc_info=True)
            return {}