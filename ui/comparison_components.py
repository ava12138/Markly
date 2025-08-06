"""质检对比相关的UI组件
专门处理质检对比界面的各种显示和交互组件
"""
from __future__ import annotations

import streamlit as st
from services import ComparisonService
import logging
from typing import Optional

logger = logging.getLogger(__name__)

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
    def clear_mismatched_data(
        exam_id: str,
        question_id: Optional[int] = None,
        compare_flag: Optional[int] = None,
        clear_recognition: bool = False
    ):
        """清空不一致数据"""
        try:
            result = ComparisonService.clear_mismatched_data(exam_id, question_id, compare_flag, clear_recognition)
            affected_count = result.get('affected_count', 0)
            
            # 构建筛选条件描述
            filter_desc = []
            if question_id is not None:
                filter_desc.append(f"题号{question_id}")
            if compare_flag is not None:
                flag_desc = {0: "不一致", 1: "一致", 2: "阈值内"}.get(compare_flag, "未知")
                filter_desc.append(flag_desc)
            
            if filter_desc:
                filter_text = f"（筛选条件：{', '.join(filter_desc)}）"
            else:
                filter_text = "（全部数据）"
            
            clear_type = "识别内容和评分" if clear_recognition else "评分"
            st.success(f"✅ 成功清空 {affected_count} 条不一致记录的{clear_type}{filter_text}")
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
            
            # 清理选项
            st.markdown("### 🗑️ 清理选项")
            clear_recognition = st.checkbox(
                "同时清除识别内容", 
                key="clear_recognition_option", 
                help="勾选后将同时清除OCR识别的内容，不勾选则只清除评分",
                value=False
            )
                        
            if st.button("🗑️ 清空不一致数据", key="clear_mismatched", use_container_width=True):
                # 获取当前选中的试卷ID
                exams = ComparisonService.get_exam_list()
                if exams:
                    # 从session state获取当前选中的试卷
                    current_exam_id = st.session_state.get('current_exam_id')
                    if current_exam_id:
                        # 获取当前的筛选条件
                        question_id = st.session_state.get('question_id_filter')
                        if question_id and question_id != "全部":
                            question_id = int(question_id)
                        else:
                            question_id = None
                        
                        # 获取逐题筛选的比对结果
                        item_flag_filter = st.session_state.get('item_flag_filter')
                        compare_flag = None
                        if item_flag_filter and item_flag_filter != "全部":
                            flag_map = {"一致": 1, "阈值内": 2, "不一致": 0, "异常": 3}
                            compare_flag = flag_map.get(item_flag_filter)
                        
                        ComparisonUIComponents.clear_mismatched_data(
                            current_exam_id, question_id, compare_flag, clear_recognition
                        )
                        st.toast("清空不一致数据成功")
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
        st.markdown("## 阅卷一致性质量对比")

        # 获取试卷列表
        exams = ComparisonService.get_exam_list()
        if not exams:
            st.warning("暂无可用试卷")
            return
        
        exam_options = ComparisonService.build_exam_options(exams)
        selected_exam_name = st.selectbox("选择试卷", list(exam_options.keys()), key="quality_exam_selector")
        selected_exam_id = exam_options[selected_exam_name]
        
        # 保存当前选中的试卷ID到session state
        st.session_state['current_exam_id'] = selected_exam_id

        # 总分比较区域
        st.markdown("### 📊 总分比较（人工 vs 智慧阅卷）")
        
        # 总分筛选控件
        with st.container(border=True):
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                flag_map = {"全部": None, "一致": 1, "阈值内": 2, "不一致": 0, "异常": 3}
                total_flag = flag_map[st.selectbox("结果筛选", list(flag_map.keys()), key="total_flag_filter")]
            with col2:
                total_page_size = st.selectbox("每页条数", [10, 20, 50, 100], index=1, key="total_page_size")
            with col3:
                total_page_num = st.number_input("页码", min_value=1, value=1, step=1, key="total_page_num")
            with col4:
                secret_code_search = st.text_input("搜索学生密号", key="total_secret_code_search", placeholder="输入密号搜索")
        
        # 获取总分数据
        page_data = ComparisonService.get_comparison_page_data(
            selected_exam_id,
            total_flag, total_page_num, total_page_size,
            None, 1, 10,  # 保持逐题默认
            secret_code_search if secret_code_search.strip() else None
        )
    
        # 总分统计指标 - 现代设计风格
        total_stats = page_data["total_stats"]
        col1, col2, col3, col4, col5 = st.columns(5)
        
        # 现代设计风格的统计卡片
        st.html(f"""
        <style>
        .metric-card {{
            background: linear-gradient(135deg, #ffffff 0%, #f8f9fa 100%);
            border: 1px solid rgba(0,0,0,0.08);
            border-radius: 16px;
            padding: 20px;
            text-align: center;
            margin: 8px 0;
            box-shadow: 0 2px 8px rgba(0,0,0,0.04);
            transition: all 0.3s ease;
            position: relative;
            overflow: hidden;
        }}
        .metric-card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 8px 25px rgba(0,0,0,0.1);
        }}
        .metric-card::before {{
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 3px;
            background: linear-gradient(90deg, var(--accent-color) 0%, var(--accent-color-light) 100%);
        }}
        .metric-title {{
            font-size: 13px;
            color: #6c757d;
            margin-bottom: 12px;
            font-weight: 500;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        .metric-value {{
            font-size: 28px;
            font-weight: 700;
            color: #2c3e50;
            margin-bottom: 8px;
            line-height: 1;
        }}
        .metric-delta {{
            font-size: 11px;
            font-weight: 600;
            padding: 4px 8px;
            border-radius: 12px;
            display: inline-block;
            letter-spacing: 0.3px;
        }}
        </style>
        """)
        
        with col1:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #495057; --accent-color-light: #6c757d;">
                <div class="metric-title">总分总数</div>
                <div class="metric-value">{total_stats["total_count"]}</div>
                <div class="metric-delta" style="background: rgba(73, 80, 87, 0.1); color: #495057;">全部数据</div>
            </div>
            """)
        
        with col2:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #28a745; --accent-color-light: #20c997;">
                <div class="metric-title">总分一致</div>
                <div class="metric-value">{total_stats["match_count"]}</div>
                <div class="metric-delta" style="background: rgba(40, 167, 69, 0.1); color: #28a745;">{total_stats['match_rate']:.1%}</div>
            </div>
            """)
        
        with col3:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #0c5460; --accent-color-light: #17a2b8;">
                <div class="metric-title">总分阈值内</div>
                <div class="metric-value">{total_stats["threshold_count"]}</div>
                <div class="metric-delta" style="background: rgba(12, 84, 96, 0.1); color: #0c5460;">{total_stats['threshold_rate']:.1%}</div>
            </div>
            """)
        
        with col4:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #dc3545; --accent-color-light: #fd7e14;">
                <div class="metric-title">总分不一致</div>
                <div class="metric-value">{total_stats["mismatch_count"]}</div>
                <div class="metric-delta" style="background: rgba(220, 53, 69, 0.1); color: #dc3545;">{total_stats['mismatch_rate']:.1%}</div>
            </div>
            """)
        
        with col5:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #6f42c1; --accent-color-light: #e83e8c;">
                <div class="metric-title">总分异常</div>
                <div class="metric-value">{total_stats["anomaly_count"]}</div>
                <div class="metric-delta" style="background: rgba(111, 66, 193, 0.1); color: #6f42c1;">{total_stats['anomaly_rate']:.1%}</div>
            </div>
            """)
        
        # 总分结果表格
        st.write(f"共 {page_data['total_total']} 条，当前第 {total_page_num}/{page_data['total_total_pages']} 页")
        def color_flag_map(v):
            if v == '✔':
                return 'background-color: #d4edda; color: #218838'
            elif v == '⚠':
                return 'background-color: #d1ecf1; color: #0c5460'
            elif v == '✘':
                return 'background-color: #f8d7da; color: #721c24'
            elif v == '🚨':
                return 'background-color: #e6d7f3; color: #6f42c1'
            return ''
        styled = page_data['df_total_page'][['secret_code', 'manual_score', 'ai_score', '比对']].style.map(
            color_flag_map, subset=['比对']
        )
        st.dataframe(styled, use_container_width=True, hide_index=True)
        
        st.divider()
        
        # 逐题比较区域
        st.markdown("### 📋 逐题比较（人工 vs 智慧阅卷）")
        
        # 逐题筛选控件
        with st.container(border=True):
            col1, col2, col3, col4, col5 = st.columns(5)
            with col1:
                item_flag = flag_map[st.selectbox("结果筛选", list(flag_map.keys()), key="item_flag_filter")]
            with col2:
                # 题号筛选
                available_question_ids = page_data.get("available_question_ids", [])
                question_options = ["全部"] + [str(qid) for qid in available_question_ids]
                selected_question = st.selectbox("题号筛选", question_options, key="question_id_filter")
                question_id = None if selected_question == "全部" else int(selected_question)
            with col3:
                item_page_size = st.selectbox("每页条数", [10, 20, 50, 100], index=1, key="item_page_size")
            with col4:
                item_page_num = st.number_input("页码", min_value=1, value=1, step=1, key="item_page_num")
            with col5:
                item_secret_code_search = st.text_input("搜索学生密号", key="item_secret_code_search", placeholder="输入密号搜索")
        
        # 获取逐题数据
        page_data = ComparisonService.get_comparison_page_data(
            selected_exam_id,
            total_flag, total_page_num, total_page_size,
            item_flag, item_page_num, item_page_size,
            item_secret_code_search if item_secret_code_search.strip() else None,
            question_id
        )
        
        # 逐题统计指标 - 现代设计风格
        item_stats = page_data["item_stats"]
        col1, col2, col3, col4, col5 = st.columns(5)
        
        with col1:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #495057; --accent-color-light: #6c757d;">
                <div class="metric-title">逐题总数</div>
                <div class="metric-value">{item_stats["total_count"]}</div>
                <div class="metric-delta" style="background: rgba(73, 80, 87, 0.1); color: #495057;">全部数据</div>
            </div>
            """)
        
        with col2:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #28a745; --accent-color-light: #20c997;">
                <div class="metric-title">逐题一致</div>
                <div class="metric-value">{item_stats["match_count"]}</div>
                <div class="metric-delta" style="background: rgba(40, 167, 69, 0.1); color: #28a745;">{item_stats['match_rate']:.1%}</div>
            </div>
            """)
        
        with col3:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #0c5460; --accent-color-light: #17a2b8;">
                <div class="metric-title">逐题阈值内</div>
                <div class="metric-value">{item_stats["threshold_count"]}</div>
                <div class="metric-delta" style="background: rgba(12, 84, 96, 0.1); color: #0c5460;">{item_stats['threshold_rate']:.1%}</div>
            </div>
            """)
        
        with col4:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #dc3545; --accent-color-light: #fd7e14;">
                <div class="metric-title">逐题不一致</div>
                <div class="metric-value">{item_stats["mismatch_count"]}</div>
                <div class="metric-delta" style="background: rgba(220, 53, 69, 0.1); color: #dc3545;">{item_stats['mismatch_rate']:.1%}</div>
            </div>
            """)
        
        with col5:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #6f42c1; --accent-color-light: #e83e8c;">
                <div class="metric-title">逐题异常</div>
                <div class="metric-value">{item_stats["anomaly_count"]}</div>
                <div class="metric-delta" style="background: rgba(111, 66, 193, 0.1); color: #6f42c1;">{item_stats['anomaly_rate']:.1%}</div>
            </div>
            """)
        
        # 逐题结果表格
        st.write(f"共 {page_data['item_total']} 条，当前第 {item_page_num}/{page_data['item_total_pages']} 页")
        def color_flag_map_item(v):
            if v == '✔':
                return 'background-color: #d4edda; color: #218838'
            elif v == '⚠':
                return 'background-color: #d1ecf1; color: #0c5460'
            elif v == '✘':
                return 'background-color: #f8d7da; color: #721c24'
            elif v == '🚨':
                return 'background-color: #e6d7f3; color: #6f42c1'
            return ''
        styled_item = page_data['df_item_page'][['secret_code', 'question_id', 'manual_score', 'ai_score', '比对']].style.map(
            color_flag_map_item, subset=['比对']
        )
        st.dataframe(styled_item, use_container_width=True, hide_index=True)