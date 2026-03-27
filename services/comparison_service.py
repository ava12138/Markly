"""质检对比业务逻辑服务层
负责质检对比相关的业务逻辑处理，与UI层解耦
"""
from __future__ import annotations

import logging
from typing import Dict, Any, List, Optional

from services.api_client import api_client

logger = logging.getLogger(__name__)


class ComparisonService:
    """质检对比业务逻辑服务"""
    
    @staticmethod
    def get_comparison_global_stats(exam_id: str, custom_threshold: Optional[float] = None) -> Dict[str, Any]:
        """专门获取全局统计信息（标准大厂架构）"""
        try:
            # 使用专门的全局统计API，不包含分页数据
            return api_client.get_quality_comparison_global_stats(exam_id, custom_threshold=custom_threshold)
        except Exception as e:
            logger.error(f"获取全局统计失败: {e}")
            raise
    
    @staticmethod
    def get_comparison_global_stats_with_filters(
        exam_id: str, 
        compare_flag: Optional[int] = None, 
        question_id: Optional[int] = None,
        custom_threshold: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        获取带筛选条件的全局统计信息
        
        Args:
            exam_id: 试卷ID
            compare_flag: 可选的对比标志筛选 (0-5)
            question_id: 可选的题目ID筛选
            
        Returns:
            dict: 筛选后的全局统计数据
        """
        try:
            # 使用带筛选条件的全局统计API
            return api_client.get_quality_comparison_global_stats(
                exam_id, compare_flag=compare_flag, question_id=question_id, custom_threshold=custom_threshold
            )
        except Exception as e:
            logger.error(f"获取筛选统计失败: {e}")
            raise

    @staticmethod
    def get_comparison_data(
        exam_id: str,
        comparison_type: Optional[str] = None,
        compare_flags: Optional[List[int]] = None,
        question_ids: Optional[List[int]] = None,
        secret_codes: Optional[List[str]] = None,
        page: int = 1,
        page_size: int = 20,
        order_by: str = "secret_code",
        order_desc: bool = False,
        include_global_stats: bool = False,
        custom_threshold: Optional[float] = None,
    ) -> Dict[str, Any]:
        """获取质检对比分页数据（标准大厂快速架构）"""
        try:
            if include_global_stats:
                # 返回同时包含全局统计的结果，便于根据筛选条件动态更新统计卡片
                return NULL
            else:
                # 轻量数据，仅分页数据，跳过全局统计
                return api_client.get_quality_comparison_data_only(
                    exam_id=exam_id,
                    comparison_type=comparison_type,
                    compare_flags=compare_flags,
                    question_ids=question_ids,
                    secret_codes=secret_codes,
                    page=page,
                    page_size=page_size,
                    order_by=order_by,
                    order_desc=order_desc,
                    custom_threshold=custom_threshold,
                )
        except Exception as e:
            logger.error(f"获取质检对比数据失败: {e}")
            raise
    
    @staticmethod
    def clear_mismatched_data(
        exam_id: str, 
        question_id: Optional[int] = None,
        compare_flag: Optional[int] = None,
        clear_recognition: bool = False,
        custom_threshold: Optional[float] = None
    ) -> Dict[str, Any]:
        """清空不一致数据"""
        try:
            return api_client.clear_mismatched_data(
                exam_id, 
                question_id, 
                compare_flag, 
                clear_recognition,
                custom_threshold=custom_threshold
            )
        except Exception as e:
            logger.error(f"清空不一致数据失败: {e}")
            raise
    
    @staticmethod
    def get_exam_list() -> List[Dict[str, Any]]:
        """获取试卷列表"""
        try:
            return api_client.list_exams()
        except Exception as e:
            logger.error(f"获取试卷列表失败: {e}")
            raise
    
    @staticmethod
    def build_exam_options(exams: List[Dict[str, Any]]) -> Dict[str, str]:
        """构建试卷选项字典"""
        return {
            f"{exam.get('name', exam.get('exam_id', 'unknown'))}": 
            exam.get("exam_id", "unknown") 
            for exam in exams
        }

    @staticmethod
    def export_quality_comparison(
        *,
        exam_id: str,
        comparison_type: Optional[str] = None,
        export_scope: str = "anomaly",
        compare_flags: Optional[List[int]] = None,
        question_ids: Optional[List[int]] = None,
        secret_codes: Optional[List[str]] = None,
        export_format: str = "xlsx",
        include_comment: bool = False,
    ) -> Dict[str, Any]:
        """
        导出质量对比数据，返回字节、文件名与MIME类型。
        """
        try:
            return api_client.export_quality_comparison(
                exam_id=exam_id,
                comparison_type=comparison_type,
                export_scope=export_scope,
                compare_flags=compare_flags,
                question_ids=question_ids,
                secret_codes=secret_codes,
                export_format=export_format,
                include_comment=include_comment,
            )
        except Exception as e:
            logger.error(f"导出质量对比数据失败: {e}")
            raise

    @staticmethod
    def update_threshold_placeholder(exam_id: str, threshold: float) -> None:
        """
        前端占位：更新后端对比阈值的占位方法。
        目前不执行任何后端调用，仅为UI接线预留接口。
        """
        try:
            _ = (exam_id, threshold)
        except Exception as e:
            logger.debug(f"占位阈值更新失败: {e}")
