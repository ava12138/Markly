"""质检对比相关的UI组件
专门处理质检对比界面的各种显示和交互组件
"""
from __future__ import annotations

import streamlit as st
import pandas as pd
from typing import Dict, Any, List, Optional
from utils.api_client import api_client
import logging

logger = logging.getLogger(__name__)

@st.cache_data(show_spinner=False, ttl=3600)
def get_comparison_data(exam_id):
    return api_client.get_quality_comparison(exam_id)

class ComparisonUIComponents:
    """质检对比相关的UI组件类"""
    
    @staticmethod
    def clear_comparison_cache():
        """清除质检对比相关的缓存"""
        # 清除Streamlit缓存
        st.cache_data.clear()
        # 清除session state中的DataFrame缓存
        if 'df_total' in st.session_state:
            del st.session_state['df_total']
        if 'df_item' in st.session_state:
            del st.session_state['df_item']
        if 'df_total_exam_id' in st.session_state:
            del st.session_state['df_total_exam_id']
        if 'df_item_exam_id' in st.session_state:
            del st.session_state['df_item_exam_id']
        st.success("✅ 缓存已清除")
    
    @staticmethod
    def clear_mismatched_data(exam_id: str):
        """清空不一致数据"""
        try:
            result = api_client.clear_mismatched_data(exam_id)
            st.success(f"✅ 成功清空 {result.get('affected_count', 0)} 条不一致的记录")
            # 清除缓存，强制重新加载数据
            ComparisonUIComponents.clear_comparison_cache()
            st.rerun()
        except Exception as e:
            st.error(f"❌ 清空失败: {str(e)}")
    
    @staticmethod
    def show_comparison_sidebar():
        """显示质检对比侧边栏"""
        with st.sidebar:
            st.markdown("## 🔍 质检对比控制面板")
            
            # 快速操作
            st.markdown("### ⚡ 快速操作")
            
            if st.button("🔄 刷新缓存", key="refresh_cache", use_container_width=True):
                ComparisonUIComponents.clear_comparison_cache()
                st.rerun()
            
            if st.button("🗑️ 清空不一致数据", key="clear_mismatched", use_container_width=True):
                # 获取当前选中的试卷ID
                exams = api_client.list_exams()
                if exams:
                    exam_options = {f"{exam.get('name', exam.get('exam_id', 'unknown'))}": exam.get("exam_id", "unknown") for exam in exams}
                    # 从session state获取当前选中的试卷
                    current_exam_id = st.session_state.get('current_exam_id')
                    if current_exam_id:
                        ComparisonUIComponents.clear_mismatched_data(current_exam_id)
                    else:
                        st.warning("请先选择试卷")
                else:
                    st.warning("暂无可用试卷")
            
            # 帮助信息
            st.markdown("---")
            st.markdown("### ❓ 帮助")
            with st.expander("使用说明"):
                st.markdown("""
                **质检对比说明**:
                1. 选择要对比的试卷
                2. 查看总分比较和逐题比较结果
                3. 使用筛选功能查看特定比对结果
                4. 对于不一致的数据，可以清空后重新处理
                
                **比对结果说明**:
                - ✔ 一致：人工与AI评分完全一致
                - ⚠ 阈值内：人工与AI评分在允许误差范围内
                - ✘ 不一致：人工与AI评分超出允许误差范围
                
                **注意事项**:
                - 阈值根据题目类型动态计算
                - 填空题不允许误差
                - 主观题允许1分误差
                - 总分阈值 = 主观题数量 × 1
                """)
            
            # 显示最后更新时间
            st.markdown("---")
            import time
            st.caption(f"📅 最后更新: {time.strftime('%H:%M:%S')}")
    
    @staticmethod
    def show_quality_comparison():
        """
        展示人工阅卷与智慧阅卷分数对比，包括总分比较、逐题比较和统计信息。
        比较结果：1=一致（绿色），0=不一致（红色），2=阈值内（橙色）。
        """  
        import pandas as pd

        st.markdown("## 🧐 阅卷一致性质量对比")

        exams = api_client.list_exams()
        if not exams:
            st.warning("暂无可用试卷")
            return
        exam_options = {f"{exam.get('name', exam.get('exam_id', 'unknown'))}": exam.get("exam_id", "unknown") for exam in exams}
        selected_exam_name = st.selectbox("选择试卷", list(exam_options.keys()), key="quality_exam_selector")
        selected_exam_id = exam_options[selected_exam_name]
        
        # 保存当前选中的试卷ID到session state
        st.session_state['current_exam_id'] = selected_exam_id

        # 缓存API数据
        comparison_data = get_comparison_data(selected_exam_id)

        # 只在exam_id变化时构建DataFrame，并加好'比对'列
        if 'df_total' not in st.session_state or st.session_state.get('df_total_exam_id') != selected_exam_id:
            df_total = pd.DataFrame(comparison_data.get("total_comparison", []))
            if not df_total.empty:
                df_total['比对'] = df_total['compare_flag'].map(lambda f: '✔' if f==1 else ('⚠' if f==2 else '✘'))
            st.session_state['df_total'] = df_total
            st.session_state['df_total_exam_id'] = selected_exam_id
        if 'df_item' not in st.session_state or st.session_state.get('df_item_exam_id') != selected_exam_id:
            df_item = pd.DataFrame(comparison_data.get("item_comparison", []))
            if not df_item.empty:
                df_item['比对'] = df_item['compare_flag'].map(lambda f: '✔' if f==1 else ('⚠' if f==2 else '✘'))
            st.session_state['df_item'] = df_item
            st.session_state['df_item_exam_id'] = selected_exam_id

        df_total = st.session_state['df_total']
        df_item = st.session_state['df_item']
        
        flag_map = {
            "全部": None,
            "一致": 1,
            "阈值内": 2,
            "不一致": 0
        }
        # 2. 总分比较（筛选+分页）
        st.markdown("### 总分比较（人工 vs 智慧阅卷）")
        
        # 总分比较统计信息
        if not df_total.empty:
            total_stats = {
                "total_count": len(df_total),
                "match_count": len(df_total[df_total['compare_flag'] == 1]),
                "threshold_count": len(df_total[df_total['compare_flag'] == 2]),
                "mismatch_count": len(df_total[df_total['compare_flag'] == 0])
            }
            total_stats.update({
                "match_rate": total_stats["match_count"] / total_stats["total_count"] if total_stats["total_count"] > 0 else 0,
                "threshold_rate": total_stats["threshold_count"] / total_stats["total_count"] if total_stats["total_count"] > 0 else 0,
                "mismatch_rate": total_stats["mismatch_count"] / total_stats["total_count"] if total_stats["total_count"] > 0 else 0
            })
            
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("总分总数", total_stats["total_count"])
            with col2:
                st.metric("总分一致", total_stats["match_count"], delta=f"{total_stats['match_rate']:.1%}", delta_color="normal")
            with col3:
                st.metric("总分阈值内", total_stats["threshold_count"], delta=f"{total_stats['threshold_rate']:.1%}", delta_color="off")
            with col4:
                st.metric("总分不一致", total_stats["mismatch_count"], delta=f"{total_stats['mismatch_rate']:.1%}", delta_color="inverse")
        
        if not df_total.empty:
            selected_flag = st.selectbox("筛选比对结果", list(flag_map.keys()), key="total_flag_filter")
            flag_value = flag_map[selected_flag]
            if flag_value is not None:
                df_total_filtered = df_total[df_total['compare_flag'] == flag_value]
            else:
                df_total_filtered = df_total
            total_page_size = st.selectbox("总分每页显示条数", [10, 20, 50, 100], index=1, key="total_page_size")
            total_total = len(df_total_filtered)
            total_total_pages = max(1, (total_total + total_page_size - 1) // total_page_size)
            total_page_num = st.number_input("总分页码", min_value=1, max_value=total_total_pages, value=1, step=1, key="total_page_num")
            start = (total_page_num - 1) * total_page_size
            end = start + total_page_size
            df_total_page = df_total_filtered.iloc[start:end]
            st.write(f"共 {total_total} 条，当前第 {total_page_num}/{total_total_pages} 页")
            def color_flag_map(v):
                if v == '✔':
                    return 'background-color: #d4edda; color: #218838'
                elif v == '⚠':
                    return 'background-color: #fff3cd; color: #856404'
                elif v == '✘':
                    return 'background-color: #f8d7da; color: #721c24'
                return ''
            styled = df_total_page[['secret_code', 'manual_score', 'ai_score', '比对']].style.map(
                color_flag_map, subset=['比对']
            )
            st.dataframe(styled, use_container_width=True, hide_index=True)
        else:
            st.info("暂无总分对比数据")

        st.divider()

        # 3. 逐题比较（筛选+分页）
        st.markdown("### 逐题比较（人工 vs 智慧阅卷）")
        
        # 逐题比较统计信息
        if not df_item.empty:
            item_stats = {
                "total_count": len(df_item),
                "match_count": len(df_item[df_item['compare_flag'] == 1]),
                "threshold_count": len(df_item[df_item['compare_flag'] == 2]),
                "mismatch_count": len(df_item[df_item['compare_flag'] == 0])
            }
            item_stats.update({
                "match_rate": item_stats["match_count"] / item_stats["total_count"] if item_stats["total_count"] > 0 else 0,
                "threshold_rate": item_stats["threshold_count"] / item_stats["total_count"] if item_stats["total_count"] > 0 else 0,
                "mismatch_rate": item_stats["mismatch_count"] / item_stats["total_count"] if item_stats["total_count"] > 0 else 0
            })
            
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("逐题总数", item_stats["total_count"])
            with col2:
                st.metric("逐题一致", item_stats["match_count"], delta=f"{item_stats['match_rate']:.1%}", delta_color="normal")
            with col3:
                st.metric("逐题阈值内", item_stats["threshold_count"], delta=f"{item_stats['threshold_rate']:.1%}", delta_color="off")
            with col4:
                st.metric("逐题不一致", item_stats["mismatch_count"], delta=f"{item_stats['mismatch_rate']:.1%}", delta_color="inverse")
        
        if not df_item.empty:
            selected_flag_item = st.selectbox("筛选比对结果（逐题）", list(flag_map.keys()), key="item_flag_filter")
            flag_value_item = flag_map[selected_flag_item]
            if flag_value_item is not None:
                df_item_filtered = df_item[df_item['compare_flag'] == flag_value_item]
            else:
                df_item_filtered = df_item
            item_page_size = st.selectbox("逐题每页显示条数", [10, 20, 50, 100], index=1, key="item_page_size")
            item_total = len(df_item_filtered)
            item_total_pages = max(1, (item_total + item_page_size - 1) // item_page_size)
            item_page_num = st.number_input("逐题页码", min_value=1, max_value=item_total_pages, value=1, step=1, key="item_page_num")
            start = (item_page_num - 1) * item_page_size
            end = start + item_page_size
            df_item_page = df_item_filtered.iloc[start:end]
            st.write(f"共 {item_total} 条，当前第 {item_page_num}/{item_total_pages} 页")
            def color_flag_map_item(v):
                if v == '✔':
                    return 'background-color: #d4edda; color: #218838'
                elif v == '⚠':
                    return 'background-color: #fff3cd; color: #856404'
                elif v == '✘':
                    return 'background-color: #f8d7da; color: #721c24'
                return ''
            styled_item = df_item_page[['secret_code', 'question_id', 'manual_score', 'ai_score', '比对']].style.map(
                color_flag_map_item, subset=['比对']
            )
            st.dataframe(styled_item, use_container_width=True, hide_index=True)
        else:
            st.info("暂无逐题对比数据")