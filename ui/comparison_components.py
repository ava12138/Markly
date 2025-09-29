"""质检对比相关的UI组件
专门处理质检对比界面的各种显示和交互组件
"""
from __future__ import annotations

import streamlit as st
from services import ComparisonService
import logging
from typing import Optional

from services.exam_service import ExamService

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
            
            # 添加独立的筛选控件，避免session_state传递问题
            st.markdown("#### 筛选条件")
            
            # 题号筛选
            current_exam_id = st.session_state.get('current_exam_id')
            question_options = ComparisonUIComponents._get_question_options_for_exam(current_exam_id)
            
            sidebar_question_filter = st.selectbox(
                "题号筛选",
                options=question_options,
                key="sidebar_question_filter",
                help="选择要清理的题号，选择'全部'将清理所有题目"
            )
                       
            # 比对结果筛选
            sidebar_flag_filter = st.selectbox(
                "比对结果筛选",
                options=["全部", "不一致", "一致", "阈值内", "异常"],
                key="sidebar_flag_filter",
                help="选择要清理的比对结果类型"
            )
            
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
                        # 使用侧边栏独立的筛选条件，避免session_state传递问题
                        # 解析筛选条件
                        question_id, compare_flag = ComparisonUIComponents._parse_filter_conditions(
                            sidebar_question_filter, sidebar_flag_filter
                        )
                        
                        # 添加调试日志，帮助排查问题
                        logger.info(f"清理不一致数据 - 试卷ID: {current_exam_id}, 题号筛选: {sidebar_question_filter} -> {question_id}, 比对结果筛选: {sidebar_flag_filter} -> {compare_flag}, 清除识别内容: {clear_recognition}")
                        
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
    def show_quality_comparison(selected_exam_id: str = None):
        """
        展示人工阅卷与智慧阅卷分数对比，包括总分比较、逐题比较和统计信息。
        比较结果：1=一致（绿色），0=不一致（红色），2=阈值内（橙色）。
        
        Args:
            selected_exam_id: 选中的试卷ID，如果为None则使用全局选择器
        """  
        st.markdown("## 阅卷一致性质量对比")

        # 如果没有传入试卷ID，则需要自己处理
        if selected_exam_id is None:
            from ui.global_components import GlobalUIComponents
            # 检查 session 中是否有试卷列表，没有则获取
            if 'all_exams_list' not in st.session_state or not st.session_state['all_exams_list']:
                try:
                    st.session_state['all_exams_list'] = ExamService.list_exams()
                except Exception as e:
                    logger.error(f"在质检对比组件中获取试卷列表失败: {e}")
                    st.session_state['all_exams_list'] = []
            
            exams_list = st.session_state.get('all_exams_list', [])

            selected_exam_id = GlobalUIComponents.create_global_exam_selector(
                exams=exams_list,
                label="选择试卷",
                key="comparison_exam_selector"
            )
            if not selected_exam_id:
                st.warning("没有可用的试卷进行分析，请先在“试卷录入”页面上传。")
                return
        
        # 保存当前选中的试卷ID到session state
        st.session_state['current_exam_id'] = selected_exam_id

        # 专门获取全局统计（标准大厂架构）- 使用缓存版本
        cached_global_stats = ComparisonUIComponents._get_cached_global_stats(selected_exam_id)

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
        
        # 检测筛选条件变化，清除分页缓存
        current_filter_state = f"{total_flag}_{secret_code_search}_{total_page_size}"
        filter_cache_key = f"total_filter_state_{selected_exam_id}"
        if st.session_state.get(filter_cache_key) != current_filter_state:
            # 筛选条件变了，清除分页缓存
            cache_key_total = f"total_pages_cache_{selected_exam_id}"
            if cache_key_total in st.session_state:
                del st.session_state[cache_key_total]
            st.session_state[filter_cache_key] = current_filter_state
        
        # 获取总分数据
        total_secret_codes = [secret_code_search] if secret_code_search and secret_code_search.strip() else None
        total_compare_flags = [total_flag] if total_flag is not None else None
        
        try:
            # 使用快速分页API获取总分数据（标准大厂架构）
            total_response = ComparisonService.get_comparison_data(
                exam_id=selected_exam_id,
                comparison_type="total",
                compare_flags=total_compare_flags,
                secret_codes=total_secret_codes,
                page=total_page_num,
                page_size=total_page_size,
                order_by="secret_code",
                order_desc=False
            )
        except Exception as e:
            st.error(f"🚨 获取总分数据失败: {e}")
            st.write(f"📋 请求参数: comparison_type=total, page={total_page_num}, page_size={total_page_size}")
            return
    
        # 总分统计指标 - 直接使用后端返回的结构化数据
        comparison_type_stats = cached_global_stats.get("comparison_type_stats", {})
        total_flag_stats = comparison_type_stats.get("total", {})
        
        # 直接使用后端计算好的数据，避免前端重复计算
        total_stats = {
            "total_count": total_flag_stats.get("total_count", 0),
            "match_count": total_flag_stats.get("match_count", 0),
            "threshold_count": total_flag_stats.get("threshold_count", 0), 
            "mismatch_count": total_flag_stats.get("mismatch_count", 0),
            "anomaly_count": total_flag_stats.get("absent_count", 0),  # absent_count对应异常
            "match_rate": total_flag_stats.get("match_rate", 0.0) / 100,  # 后端返回百分比，前端转为小数
            "threshold_rate": (total_flag_stats.get("threshold_count", 0) / total_flag_stats.get("total_count", 1)) if total_flag_stats.get("total_count", 0) > 0 else 0.0,
            "mismatch_rate": total_flag_stats.get("mismatch_rate", 0.0) / 100,  # 后端返回百分比，前端转为小数
            "anomaly_rate": (total_flag_stats.get("absent_count", 0) / total_flag_stats.get("total_count", 1)) if total_flag_stats.get("total_count", 0) > 0 else 0.0,
        }

        # 使用现代化设计的统计卡片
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
            font-size: 14px;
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
        total_pagination = total_response.get("pagination", {})
        total_items = total_response.get("items", [])
        
        # 智能分页显示与缓存（解决Streamlit重新运行问题）
        total_records = total_pagination.get('total_records', 0)
        total_pages = total_pagination.get('total_pages', 1)
        has_next = total_pagination.get('has_next', False)
        
        # 缓存分页信息到session state
        cache_key_total = f"total_pages_cache_{selected_exam_id}"
        if total_records != -1:
            # 第一页获得了准确数据，缓存起来
            st.session_state[cache_key_total] = {
                'total_records': total_records,
                'total_pages': total_pages
            }
            st.write(f"共 {total_records} 条，第 {total_page_num}/{total_pages} 页")
        else:
            # 快速分页模式，尝试使用缓存
            cached_info = st.session_state.get(cache_key_total, {})
            cached_total_pages = cached_info.get('total_pages', None)
            cached_total_records = cached_info.get('total_records', None)
            
            if cached_total_pages and cached_total_records:
                # 有缓存信息，显示准确页数
                st.write(f"共 {cached_total_records} 条，第 {total_page_num}/{cached_total_pages} 页")
            else:
                # 无缓存，使用智能显示
                if has_next:
                    st.write(f"第 {total_page_num}/多页，显示 {len(total_items)} 条数据")
                else:
                    if total_page_num == 1:
                        st.write(f"第 {total_page_num}/1页，显示 {len(total_items)} 条数据")
                    else:
                        st.write(f"第 {total_page_num}/{total_page_num}页，显示 {len(total_items)} 条数据")
        
        # 转换API数据为DataFrame格式
        import pandas as pd
        df_total_page = pd.DataFrame([
            {
                "secret_code": item["secret_code"],
                "manual_score": item["manual_score"],
                "ai_score": item["ai_score"],
                "比对": '✔' if item["compare_flag"]==1 else ('⚠' if item["compare_flag"]==2 else ('🚨' if item["compare_flag"]==3 else '✘'))
            }
            for item in total_items
        ])
        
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
        
        if not df_total_page.empty:
            styled = df_total_page[['secret_code', 'manual_score', 'ai_score', '比对']].style.map(
                color_flag_map, subset=['比对']
            )
            st.dataframe(styled, use_container_width=True, hide_index=True)
        else:
            st.info("没有符合条件的总分对比数据")
        
        st.divider()
        
        # 逐题比较区域（详细数据和筛选）
        st.markdown("### 📋 逐题比较详情")
        
        # 获取可用题号列表（从试卷信息中直接获取，避免不必要的API调用）
        try:
            exam_paper = ExamService.get_exam_paper(selected_exam_id)
            questions = exam_paper.get("questions", [])
            
            
            # 尝试不同的字段名
            if questions and len(questions) > 0:
                first_q = questions[0]
                if "question_id" in first_q:
                    available_question_ids = sorted([q["question_id"] for q in questions])
                elif "id" in first_q:
                    available_question_ids = sorted([q["id"] for q in questions])
                else:
                    st.warning(f"未找到题号字段，可用字段: {list(first_q.keys())}")
                    available_question_ids = []
            else:
                available_question_ids = []
        except Exception as e:
            st.warning(f"获取题号列表失败: {e}")
            available_question_ids = []
        
        # 逐题筛选控件
        with st.container(border=True):
            col1, col2, col3, col4, col5 = st.columns(5)
            with col1:
                flag_map = {"全部": None, "一致": 1, "阈值内": 2, "不一致": 0, "异常": 3}
                item_flag = flag_map[st.selectbox("结果筛选", list(flag_map.keys()), key="item_flag_filter")]
            with col2:
                # 题号筛选 - 直接使用从试卷信息获取的题号列表
                question_options = ["全部"] + [str(qid) for qid in available_question_ids]
                selected_question = st.selectbox("题号筛选", question_options, key="question_id_filter")
                question_id = None if selected_question == "全部" else int(selected_question)
            with col3:
                item_page_size = st.selectbox("每页条数", [10, 20, 50, 100], index=1, key="item_page_size")
            with col4:
                item_page_num = st.number_input("页码", min_value=1, value=1, step=1, key="item_page_num")
            with col5:
                item_secret_code_search = st.text_input("搜索学生密号", key="item_secret_code_search", placeholder="输入密号搜索")
        
        # 检测逐题筛选条件变化，清除分页缓存
        current_item_filter_state = f"{item_flag}_{question_id}_{item_secret_code_search}_{item_page_size}"
        item_filter_cache_key = f"item_filter_state_{selected_exam_id}"
        if st.session_state.get(item_filter_cache_key) != current_item_filter_state:
            # 筛选条件变了，清除分页缓存
            cache_key_item = f"item_pages_cache_{selected_exam_id}"
            if cache_key_item in st.session_state:
                del st.session_state[cache_key_item]
            st.session_state[item_filter_cache_key] = current_item_filter_state
        
        # 获取逐题数据
        item_secret_codes = [item_secret_code_search] if item_secret_code_search and item_secret_code_search.strip() else None
        item_compare_flags = [item_flag] if item_flag is not None else None
        item_question_ids = [question_id] if question_id is not None else None
        
        try:
            # 使用快速分页API获取逐题数据（标准大厂架构）
            item_response = ComparisonService.get_comparison_data(
                exam_id=selected_exam_id,
                comparison_type="item",
                compare_flags=item_compare_flags,
                question_ids=item_question_ids,
                secret_codes=item_secret_codes,
                page=item_page_num,
                page_size=item_page_size,
                order_by="secret_code",
                order_desc=False
            )
        except Exception as e:
            st.error(f"🚨 获取逐题数据失败: {e}")
            st.write(f"📋 请求参数: comparison_type=item, page={item_page_num}, page_size={item_page_size}")
            st.write(f"📋 筛选条件: question_ids={item_question_ids}, compare_flags={item_compare_flags}")
            return
        
        # 逐题统计指标 - 直接使用后端返回的结构化数据  
        item_flag_stats = comparison_type_stats.get("item", {})
        
        # 直接使用后端计算好的数据，避免前端重复计算
        item_stats = {
            "total_count": item_flag_stats.get("total_count", 0),
            "match_count": item_flag_stats.get("match_count", 0),
            "threshold_count": item_flag_stats.get("threshold_count", 0),
            "mismatch_count": item_flag_stats.get("mismatch_count", 0),
            "anomaly_count": item_flag_stats.get("absent_count", 0),  # absent_count对应异常
            "match_rate": item_flag_stats.get("match_rate", 0.0) / 100,  # 后端返回百分比，前端转为小数
            "threshold_rate": (item_flag_stats.get("threshold_count", 0) / item_flag_stats.get("total_count", 1)) if item_flag_stats.get("total_count", 0) > 0 else 0.0,
            "mismatch_rate": item_flag_stats.get("mismatch_rate", 0.0) / 100,  # 后端返回百分比，前端转为小数 
            "anomaly_rate": (item_flag_stats.get("absent_count", 0) / item_flag_stats.get("total_count", 1)) if item_flag_stats.get("total_count", 0) > 0 else 0.0,
        }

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
        item_pagination = item_response.get("pagination", {})
        item_items = item_response.get("items", [])
        
        # 智能分页显示与缓存（解决Streamlit重新运行问题）
        item_records = item_pagination.get('total_records', 0)
        item_pages = item_pagination.get('total_pages', 1)
        item_has_next = item_pagination.get('has_next', False)
        
        # 缓存逐题分页信息到session state
        cache_key_item = f"item_pages_cache_{selected_exam_id}"
        if item_records != -1:
            # 第一页获得了准确数据，缓存起来
            st.session_state[cache_key_item] = {
                'total_records': item_records,
                'total_pages': item_pages
            }
            st.write(f"共 {item_records} 条，第 {item_page_num}/{item_pages} 页")
        else:
            # 快速分页模式，尝试使用缓存
            cached_info = st.session_state.get(cache_key_item, {})
            cached_item_pages = cached_info.get('total_pages', None)
            cached_item_records = cached_info.get('total_records', None)
            
            if cached_item_pages and cached_item_records:
                # 有缓存信息，显示准确页数
                st.write(f"共 {cached_item_records} 条，第 {item_page_num}/{cached_item_pages} 页")
            else:
                # 无缓存，使用智能显示
                if item_has_next:
                    st.write(f"第 {item_page_num}/多页，显示 {len(item_items)} 条数据")
                else:
                    if item_page_num == 1:
                        st.write(f"第 {item_page_num}/1页，显示 {len(item_items)} 条数据")
                    else:
                        st.write(f"第 {item_page_num}/{item_page_num}页，显示 {len(item_items)} 条数据")
        
        # 转换API数据为DataFrame格式
        df_item_page = pd.DataFrame([
            {
                "secret_code": item["secret_code"],
                "question_id": item["question_id"],
                "manual_score": item["manual_score"],
                "ai_score": item["ai_score"],
                "比对": '✔' if item["compare_flag"]==1 else ('⚠' if item["compare_flag"]==2 else ('🚨' if item["compare_flag"]==3 else '✘'))
            }
            for item in item_items
        ])
        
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
        
        if not df_item_page.empty:
            styled_item = df_item_page[['secret_code', 'question_id', 'manual_score', 'ai_score', '比对']].style.map(
                color_flag_map_item, subset=['比对']
            )
            st.dataframe(styled_item, use_container_width=True, hide_index=True)
        else:
            st.info("没有符合条件的逐题对比数据")

    @staticmethod
    def _get_question_options_for_exam(exam_id: str) -> List[str]:
        """
        获取指定试卷的题号选项列表
        
        Args:
            exam_id: 试卷ID
            
        Returns:
            题号选项列表，包含"全部"选项
        """
        if not exam_id:
            return ["全部"]
            
        # 使用缓存键避免重复API调用
        cache_key = f"question_options_{exam_id}"
        if cache_key in st.session_state:
            return st.session_state[cache_key]
        
        try:
            exam_paper = ExamService.get_exam_paper(exam_id)
            questions = exam_paper.get("questions", [])
            
            if not questions:
                question_options = ["全部"]
            else:
                # 提取题号并排序，处理可能的None值
                question_ids = []
                for q in questions:
                    qid = q.get("question_id") or q.get("id")
                    if qid is not None:
                        question_ids.append(qid)
                
                if question_ids:
                    sorted_ids = sorted(question_ids)
                    question_options = ["全部"] + [str(qid) for qid in sorted_ids]
                else:
                    question_options = ["全部"]
            
            # 缓存结果
            st.session_state[cache_key] = question_options
            return question_options
            
        except Exception as e:
            logger.warning(f"获取试卷 {exam_id} 的题号列表失败: {e}")
            # 返回默认选项，不阻断用户操作
            return ["全部"]

    @staticmethod
    def _parse_filter_conditions(sidebar_question_filter: str, sidebar_flag_filter: str) -> tuple:
        """
        解析筛选条件，返回题号ID和比对标志
        
        Args:
            sidebar_question_filter: 侧边栏题号筛选值
            sidebar_flag_filter: 侧边栏比对结果筛选值
            
        Returns:
            tuple: (question_id, compare_flag)
        """
        # 解析题号筛选条件
        question_id = None
        if sidebar_question_filter and sidebar_question_filter != "全部":
            try:
                question_id = int(sidebar_question_filter)
            except (ValueError, TypeError):
                logger.warning(f"无效的题号筛选值: {sidebar_question_filter}")
                question_id = None
        
        # 解析比对结果筛选条件
        compare_flag = None
        if sidebar_flag_filter and sidebar_flag_filter != "全部":
            flag_map = {"一致": 1, "阈值内": 2, "不一致": 0, "异常": 3}
            compare_flag = flag_map.get(sidebar_flag_filter)
            if compare_flag is None:
                logger.warning(f"无效的比对结果筛选值: {sidebar_flag_filter}")
        
        return question_id, compare_flag

    @staticmethod
    @st.cache_data(ttl=300, show_spinner=False)  # 缓存5分钟，避免频繁查询数据库
    def _get_cached_global_stats(exam_id: str) -> dict:
        """
        获取带缓存的全局统计信息
        
        Args:
            exam_id: 试卷ID
            
        Returns:
            dict: 全局统计信息字典
        """
        try:
            global_response = ComparisonService.get_comparison_global_stats(exam_id)
            return global_response.get("global_stats", {})
        except Exception as e:
            logger.error(f"获取全局统计失败: {e}")
            return {}
