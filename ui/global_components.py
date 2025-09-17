"""全局UI组件
提供跨页面共享的UI组件，如全局试卷选择器等
"""
from __future__ import annotations

import streamlit as st
from typing import Optional, Dict, Any, List
from services.session_service import SessionManager
from services import ExamService

class GlobalUIComponents:
    """全局UI组件类"""
    
    @staticmethod
    def create_global_exam_selector(
        exams: List[Dict[str, Any]], # 新增参数，直接接收试卷列表
        label: str = "选择试卷",
        key: str = "global_exam_selector",
        default_exam_id: Optional[str] = None,
        show_exam_id: bool = True
    ) -> Optional[str]:
        """
        创建全局试卷选择器 (已重构为接收数据模式)。
        
        Args:
            exams: 包含试卷信息的字典列表，由页面层统一提供。
            label: 选择器标签
            key: 唯一标识符
            default_exam_id: 默认选中的试卷ID
            show_exam_id: 是否在选择器中显示试卷ID
            
        Returns:
            选中的试卷ID，如果没有试卷则返回None
        """
        try:
            # 移除内部的数据获取逻辑
            # exams = ExamService.list_exams()
            
            if not exams:
                st.warning("暂无可用试卷")
                return None
            
            # 构建选项
            exam_options = {}
            for exam in exams:
                exam_name = exam.get('name', exam.get('exam_id', 'unknown'))
                exam_id = exam.get("exam_id", "unknown")
                
                if show_exam_id:
                    display_name = f"{exam_name} ({exam_id})"
                else:
                    display_name = exam_name
                
                exam_options[display_name] = exam_id
            
            # 获取当前选中的试卷ID
            current_exam_id = st.session_state.get("global_selected_exam_id", default_exam_id)
            
            # 如果当前选中的试卷不在选项中，选择第一个
            if current_exam_id and current_exam_id not in exam_options.values():
                current_exam_id = list(exam_options.values())[0] if exam_options else None
            
            # 如果没有当前选中的试卷，选择第一个
            if not current_exam_id and exam_options:
                current_exam_id = list(exam_options.values())[0]
            
            # 创建选择器
            selected_display_name = st.selectbox(
                label,
                options=list(exam_options.keys()),
                key=key,
                index=list(exam_options.values()).index(current_exam_id) if current_exam_id in exam_options.values() else 0
            )
            
            selected_exam_id = exam_options[selected_display_name]
            
            # 更新全局状态
            if selected_exam_id != st.session_state.get("global_selected_exam_id"):
                st.session_state["global_selected_exam_id"] = selected_exam_id
                # 清除相关缓存
                GlobalUIComponents._clear_exam_related_cache()
            
            return selected_exam_id
            
        except Exception as e:
            st.error(f"获取试卷列表失败: {str(e)}")
            return None
    
    @staticmethod
    def get_current_exam_id() -> Optional[str]:
        """获取当前全局选中的试卷ID"""
        return st.session_state.get("global_selected_exam_id")
    
    @staticmethod
    def set_current_exam_id(exam_id: str) -> None:
        """设置当前全局选中的试卷ID"""
        st.session_state["global_selected_exam_id"] = exam_id
        GlobalUIComponents._clear_exam_related_cache()
    
    @staticmethod
    def _clear_exam_related_cache():
        """清除试卷相关的缓存"""
        # 清除可能存在的缓存
        cache_keys_to_clear = [
            'df_total', 'df_item', 'df_total_exam_id', 'df_item_exam_id',
            'grading_status_cache', 'comparison_cache'
        ]
        
        for key in cache_keys_to_clear:
            if key in st.session_state:
                del st.session_state[key]
        
        # 清除Streamlit缓存
        try:
            st.cache_data.clear()
        except:
            pass 