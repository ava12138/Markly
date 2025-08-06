"""质检对比业务逻辑服务层
负责质检对比相关的业务逻辑处理，与UI层解耦
"""
from __future__ import annotations

import logging
from typing import Dict, Any, List, Optional, Tuple
import pandas as pd

from services.api_client import api_client
from typing import Optional
# 移除循环导入
from streamlit import cache_data

logger = logging.getLogger(__name__)


@cache_data(show_spinner=False, ttl=3600)
def get_comparison_data_cached(exam_id):
    return ComparisonService.get_comparison_data(exam_id)

class ComparisonService:
    """质检对比业务逻辑服务"""
    
    @staticmethod
    def get_comparison_data(exam_id: str) -> Dict[str, Any]:
        """获取质检对比数据"""
        try:
            return api_client.get_quality_comparison(exam_id)
        except Exception as e:
            logger.error(f"获取质检对比数据失败: {e}")
            raise
    
    @staticmethod
    def clear_mismatched_data(
        exam_id: str, 
        question_id: Optional[int] = None,
        compare_flag: Optional[int] = None,
        clear_recognition: bool = False
    ) -> Dict[str, Any]:
        """清空不一致数据"""
        try:
            return api_client.clear_mismatched_data(exam_id, question_id, compare_flag, clear_recognition)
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
    def process_comparison_dataframe(
        comparison_data: Dict[str, Any], 
        data_type: str
    ) -> pd.DataFrame:
        """处理对比数据为DataFrame"""
        data = comparison_data.get(f"{data_type}_comparison", [])
        df = pd.DataFrame(data)
        
        if not df.empty:
            # 添加比对结果列
            df['比对'] = df['compare_flag'].map(
                lambda f: '✔' if f == 1 else ('⚠' if f == 2 else ('🚨' if f == 3 else '✘'))
            )
        
        return df
    
    @staticmethod
    def calculate_comparison_stats(df: pd.DataFrame) -> Dict[str, Any]:
        """计算对比统计信息"""
        if df.empty:
            return {
                "total_count": 0,
                "match_count": 0,
                "threshold_count": 0,
                "mismatch_count": 0,
                "anomaly_count": 0,
                "match_rate": 0,
                "threshold_rate": 0,
                "mismatch_rate": 0,
                "anomaly_rate": 0
            }
        
        stats = {
            "total_count": len(df),
            "match_count": len(df[df['compare_flag'] == 1]),
            "threshold_count": len(df[df['compare_flag'] == 2]),
            "mismatch_count": len(df[df['compare_flag'] == 0]),
            "anomaly_count": len(df[df['compare_flag'] == 3])
        }
        
        # 计算比率
        total = stats["total_count"]
        stats.update({
            "match_rate": stats["match_count"] / total if total > 0 else 0,
            "threshold_rate": stats["threshold_count"] / total if total > 0 else 0,
            "mismatch_rate": stats["mismatch_count"] / total if total > 0 else 0,
            "anomaly_rate": stats["anomaly_count"] / total if total > 0 else 0
        })
        
        return stats
    
    @staticmethod
    def filter_dataframe_by_flag(
        df: pd.DataFrame, 
        flag_value: Optional[int]
    ) -> pd.DataFrame:
        """根据比对标志筛选DataFrame"""
        if flag_value is not None:
            return df[df['compare_flag'] == flag_value]
        return df
    
    @staticmethod
    def filter_dataframe_by_secret_code(
        df: pd.DataFrame, 
        secret_code: Optional[str]
    ) -> pd.DataFrame:
        """根据学生密号筛选DataFrame"""
        if secret_code and secret_code.strip():
            return df[df['secret_code'].astype(str).str.contains(secret_code.strip(), case=False, na=False)]
        return df
    
    @staticmethod
    def filter_dataframe_by_question_id(
        df: pd.DataFrame, 
        question_id: Optional[int]
    ) -> pd.DataFrame:
        """根据题号筛选DataFrame"""
        if question_id is not None:
            # 确保数据类型匹配，将question_id转换为与DataFrame中相同的数据类型
            return df[df['question_id'].astype(int) == question_id]
        return df
    
    @staticmethod
    def get_unique_question_ids(df: pd.DataFrame) -> List[int]:
        """获取唯一的题号列表"""
        if df.empty or 'question_id' not in df.columns:
            return []
        # 确保返回的是整数类型
        return sorted(df['question_id'].astype(int).unique().tolist())
    
    @staticmethod
    def paginate_dataframe(
        df: pd.DataFrame, 
        page_num: int, 
        page_size: int
    ) -> Tuple[pd.DataFrame, int, int]:
        """分页处理DataFrame"""
        total = len(df)
        total_pages = max(1, (total + page_size - 1) // page_size)
        start = (page_num - 1) * page_size
        end = start + page_size
        
        return df.iloc[start:end], total, total_pages 

    @staticmethod
    def get_comparison_page_data(
        exam_id: str,
        total_flag: Optional[int],
        total_page: int,
        total_page_size: int,
        item_flag: Optional[int],
        item_page: int,
        item_page_size: int,
        secret_code: Optional[str] = None,
        question_id: Optional[int] = None
    ) -> dict:
        """
        获取分页、筛选、统计后的质检对比数据（总分和逐题），所有逻辑在服务层完成。
        
        Args:
            exam_id: 试卷ID
            total_flag: 总分筛选标志
            total_page: 总分页码
            total_page_size: 总分每页条数
            item_flag: 逐题筛选标志
            item_page: 逐题页码
            item_page_size: 逐题每页条数
            secret_code: 学生密号搜索
            question_id: 题号筛选
        """
        
        comparison_data = get_comparison_data_cached(exam_id)
        
        # 总分数据处理
        df_total = pd.DataFrame(comparison_data.get("total_comparison", []))
        if not df_total.empty:
            df_total['比对'] = df_total['compare_flag'].map(
                lambda f: '✔' if f==1 else ('⚠' if f==2 else ('🚨' if f==3 else '✘'))
            )
        
        # 总分筛选：先按密号搜索，再按标志筛选
        df_total_filtered = ComparisonService.filter_dataframe_by_secret_code(df_total, secret_code)
        df_total_filtered = ComparisonService.filter_dataframe_by_flag(df_total_filtered, total_flag)
        
        total_total = len(df_total_filtered)
        total_total_pages = max(1, (total_total + total_page_size - 1) // total_page_size)
        start = (total_page - 1) * total_page_size
        end = start + total_page_size
        df_total_page = df_total_filtered.iloc[start:end]
        total_stats = ComparisonService.calculate_comparison_stats(df_total_filtered)
        
        # 逐题数据处理
        df_item = pd.DataFrame(comparison_data.get("item_comparison", []))
        if not df_item.empty:
            df_item['比对'] = df_item['compare_flag'].map(
                lambda f: '✔' if f==1 else ('⚠' if f==2 else ('🚨' if f==3 else '✘'))
            )
        
        # 逐题筛选：先按题号筛选，再按密号搜索，最后按标志筛选
        df_item_filtered = ComparisonService.filter_dataframe_by_question_id(df_item, question_id)
        df_item_filtered = ComparisonService.filter_dataframe_by_secret_code(df_item_filtered, secret_code)
        df_item_filtered = ComparisonService.filter_dataframe_by_flag(df_item_filtered, item_flag)
        
        # 获取可用题号列表（基于原始数据，确保选项稳定）
        available_question_ids = ComparisonService.get_unique_question_ids(df_item)
        
        item_total = len(df_item_filtered)
        item_total_pages = max(1, (item_total + item_page_size - 1) // item_page_size)
        start_item = (item_page - 1) * item_page_size
        end_item = start_item + item_page_size
        df_item_page = df_item_filtered.iloc[start_item:end_item]
        item_stats = ComparisonService.calculate_comparison_stats(df_item_filtered)
        
        
        return {
            "df_total_page": df_total_page,
            "total_stats": total_stats,
            "total_total": total_total,
            "total_total_pages": total_total_pages,
            "df_item_page": df_item_page,
            "item_stats": item_stats,
            "item_total": item_total,
            "item_total_pages": item_total_pages,
            "available_question_ids": available_question_ids,
        } 