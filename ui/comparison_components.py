"""质检对比相关的UI组件
专门处理质检对比界面的各种显示和交互组件
"""
from __future__ import annotations

import streamlit as st
from services import ComparisonService
import logging
from typing import Optional, List

from services.exam_service import ExamService

logger = logging.getLogger(__name__)

class ComparisonUIComponents:
    """质检对比相关的UI组件类"""
    
    @staticmethod
    def clear_comparison_cache():
        """清除质检对比相关的缓存"""
        # 统一清理缓存数据，尽量减少对 session_state 的依赖
        try:
            st.cache_data.clear()
            # 强制清除特定方法的缓存
            ComparisonUIComponents._get_cached_global_stats.clear()
        except Exception:
            pass
        # 清理可能的临时状态（非缓存用途）
        transient_keys = [
            'export_payload',
            'current_exam_id',
        ]
        for k in transient_keys:
            if k in st.session_state:
                del st.session_state[k]
        st.success("✅ 缓存已清除")
    
    @staticmethod
    def clear_mismatched_data(
        exam_id: str,
        question_id: Optional[int] = None,
        compare_flag: Optional[int] = None,
        clear_recognition: bool = False,
        custom_threshold: Optional[float] = None
    ):
        """清空不一致数据"""
        try:
            result = ComparisonService.clear_mismatched_data(
                exam_id, 
                question_id, 
                compare_flag, 
                clear_recognition, 
                custom_threshold=custom_threshold
            )
            affected_count = result.get('affected_count', 0)
            
            # 构建筛选条件描述
            filter_desc = []
            if question_id is not None:
                filter_desc.append(f"题号{question_id}")
            if compare_flag is not None:
                flag_desc = {0: "不一致", 1: "一致", 2: "阈值内", 3: "异常", 4: "高质量", 5: "奖励分"}.get(compare_flag, "未知")
                filter_desc.append(flag_desc)
            if custom_threshold is not None:
                filter_desc.append(f"阈值{custom_threshold}")
            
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
                options=["全部", "不一致", "一致", "阈值内", "异常", "高质量", "奖励分"],
                key="sidebar_flag_filter",
                help="选择要清理的比对结果类型"
            )
            
            clear_recognition = st.checkbox(
                "同时清除识别内容", 
                key="clear_recognition_option", 
                help="勾选后将同时清除OCR识别的内容，不勾选则只清除评分",
                value=False
            )

            # 自定义阈值输入
            custom_threshold_input = st.text_input(
                "自定义清理阈值", 
                key="clear_custom_threshold", 
                placeholder="默认",
                help="输入自定义阈值用于清理不一致数据。如果不填，将使用默认规则（填空0，主观1）"
            )
            
            # 解析自定义阈值
            custom_threshold_val = None
            if custom_threshold_input and custom_threshold_input.strip():
                try:
                    custom_threshold_val = float(custom_threshold_input)
                except ValueError:
                    st.warning("输入的阈值不是有效的数字，将使用默认规则")
                        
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
                        logger.info(f"清理不一致数据 - 试卷ID: {current_exam_id}, 题号筛选: {sidebar_question_filter} -> {question_id}, 比对结果筛选: {sidebar_flag_filter} -> {compare_flag}, 清除识别内容: {clear_recognition}, 自定义阈值: {custom_threshold_val}")
                        
                        ComparisonUIComponents.clear_mismatched_data(
                            current_exam_id, question_id, compare_flag, clear_recognition, custom_threshold=custom_threshold_val
                        )
                        st.toast("清空不一致数据成功")
                    else:
                        st.warning("请先选择试卷")
                else:
                    st.warning("暂无可用试卷")
            
            # 导出选项
            st.markdown("### 📤 导出")
            export_comp_map = {"逐题": "item", "总分": "total"}
            export_comparison_type_label = st.selectbox(
                "导出比较类型",
                options=list(export_comp_map.keys()),
                key="export_comparison_type",
                help="选择导出逐题或总分比较数据"
            )
            export_comparison_type = export_comp_map[export_comparison_type_label]

            export_format_label = st.selectbox(
                "导出格式",
                options=["CSV", "XLSX"],
                key="export_format",
            )
            export_format = export_format_label.lower()

            include_comment = st.checkbox(
                "导出评分理由",
                key="export_include_comment",
                help="逐题CSV在末尾追加评分理由列（来自results.grader_comment）",
                value=False,
            )

            # 使用上面的筛选控件解析导出筛选
            exp_question_id, exp_compare_flag = ComparisonUIComponents._parse_filter_conditions(
                sidebar_question_filter, sidebar_flag_filter
            )

            if st.button("📤 生成导出文件", key="generate_export", use_container_width=True):
                current_exam_id = st.session_state.get('current_exam_id')
                if not current_exam_id:
                    st.warning("请先选择试卷")
                else:
                    try:
                        # 组装导出参数
                        export_scope = "all"
                        compare_flags = None
                        if exp_compare_flag is not None:
                            # 明确筛选某一类（包含异常=3）
                            export_scope = "all"
                            compare_flags = [exp_compare_flag]
                        else:
                            # 未指定比对结果时，导出范围由scope控制；此处默认导出全部
                            export_scope = "all"

                        question_ids = [exp_question_id] if exp_question_id is not None else None

                        result = ComparisonService.export_quality_comparison(
                            exam_id=current_exam_id,
                            comparison_type=export_comparison_type,
                            export_scope=export_scope,
                            compare_flags=compare_flags,
                            question_ids=question_ids,
                            secret_codes=None,
                            export_format=export_format,
                            include_comment=include_comment,
                        )

                        st.session_state['export_payload'] = {
                            'bytes': result.get('content', b''),
                            'filename': result.get('filename', f'quality_comparison_{current_exam_id}.bin'),
                            'mime': result.get('mime', 'application/octet-stream')
                        }
                        st.success("✅ 导出文件生成成功，请点击下载")
                    except Exception as e:
                        st.error(f"❌ 导出失败: {e}")

            if 'export_payload' in st.session_state and st.session_state['export_payload'].get('bytes'):
                payload = st.session_state['export_payload']
                st.download_button(
                    label="⬇️ 下载导出文件",
                    data=payload['bytes'],
                    file_name=payload['filename'],
                    mime=payload['mime'],
                    key="download_export_file",
                    use_container_width=True
                )
            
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
                st.warning("没有可用的试卷进行分析，请先在‘试卷录入’页面上传。")
                return
        
        # 保存当前选中的试卷ID到session state（用于侧边栏等处复用）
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
                order_desc=False,
                include_global_stats=False,  # 不包含全局统计，提高性能
            )
        except Exception as e:
            st.error(f"🚨 获取总分数据失败: {e}")
            st.write(f"📋 请求参数: comparison_type=total, page={total_page_num}, page_size={total_page_size}")
            return
    
        # 修复：使用筛选后的统计信息而非全局统计
        # 从分页响应中计算当前筛选条件下的统计信息
        total_items = total_response.get("items", [])
        total_pagination = total_response.get("pagination", {})
        
        # 基于当前筛选结果计算统计信息
        # 若希望总分统计也受阈值影响，可与逐题阈值输入共用；此处复用逐题阈值输入值
        total_stats = ComparisonUIComponents._calculate_filtered_stats(
            total_items, total_pagination, "total", question_id=None, compare_flag=total_flag, custom_threshold=st.session_state.get("item_threshold_input") and float(st.session_state.get("item_threshold_input")) if st.session_state.get("item_threshold_input") and str(st.session_state.get("item_threshold_input")).strip() else None
        )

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
                <div class="metric-delta" style="background: rgba(73, 80, 87, 0.1); color: #495057;">筛选结果</div>
            </div>
            """)
        
        with col2:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #28a745; --accent-color-light: #20c997;">
                <div class="metric-title">总分一致</div>
                <div class="metric-value">{total_stats["match_count"]}</div>
                <div class="metric-delta" style="background: rgba(40, 167, 69, 0.1); color: #28a745;">{total_stats['match_rate']:.1f}%</div>
            </div>
            """)
        
        with col3:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #0c5460; --accent-color-light: #17a2b8;">
                <div class="metric-title">总分阈值内</div>
                <div class="metric-value">{total_stats["threshold_count"]}</div>
                <div class="metric-delta" style="background: rgba(12, 84, 96, 0.1); color: #0c5460;">{total_stats['threshold_rate']:.1f}%</div>
            </div>
            """)
        
        with col4:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #dc3545; --accent-color-light: #fd7e14;">
                <div class="metric-title">总分不一致</div>
                <div class="metric-value">{total_stats["mismatch_count"]}</div>
                <div class="metric-delta" style="background: rgba(220, 53, 69, 0.1); color: #dc3545;">{total_stats['mismatch_rate']:.1f}%</div>
            </div>
            """)
        
        with col5:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #6f42c1; --accent-color-light: #e83e8c;">
                <div class="metric-title">总分异常</div>
                <div class="metric-value">{total_stats["anomaly_count"]}</div>
                <div class="metric-delta" style="background: rgba(111, 66, 193, 0.1); color: #6f42c1;">{total_stats['anomaly_rate']:.1f}%</div>
            </div>
            """)
        
        # 总分结果表格（分页文案与筛选保持一致）
        
        # 修复：智能分页显示（与筛选条件呼应）
        total_records = total_pagination.get('total_records', 0)
        total_pages = total_pagination.get('total_pages', 1)
        total_has_next = total_pagination.get('has_next', False)

        display_page = total_pagination.get('current_page', total_page_num)
        
        # 改进分页显示逻辑，确保与筛选条件一致
        if isinstance(total_records, int) and total_records >= 0 and isinstance(total_pages, int) and total_pages >= 1:
            filter_desc = []
            if total_flag is not None:
                flag_names = {0: "不一致", 1: "一致", 2: "阈值内", 3: "异常", 4: "高质量", 5: "奖励分"}
                filter_desc.append(flag_names.get(total_flag, "未知"))
            if secret_code_search and secret_code_search.strip():
                filter_desc.append(f"密号含'{secret_code_search.strip()}'")
            
            filter_text = f"（{', '.join(filter_desc)}）" if filter_desc else ""
            st.write(f"共 {total_records} 条{filter_text}")
        else:
            if total_has_next:
                st.write(f"第 {display_page}/多页，显示 {len(total_items)} 条数据")
            else:
                st.write(f"第 {display_page}/{total_pages}页，显示 {len(total_items)} 条数据")

        # 转换API数据为DataFrame格式
        import pandas as pd
        
        def get_compare_flag_display(flag):
            """获取比对标志的显示符号"""
            flag_map = {
                0: '✘',    # 不一致/out of threshold
                1: '✔',    # 完全一致/scores equal
                2: '⚠',    # 阈值内/difference <=1
                3: '🚨',   # 异常/AI scored, manual didn't
                4: '⭐',   # 高质量/high quality
                5: '🎁'    # 奖励分/reward points
            }
            return flag_map.get(flag, '?')
        
        df_total_page = pd.DataFrame([
            {
                "secret_code": item["secret_code"],
                "manual_score": item["manual_score"],
                "ai_score": item["ai_score"],
                "比对": get_compare_flag_display(item["compare_flag"])
            }
            for item in total_items
        ])
        
        def color_flag_map(v):
            """为比对标志添加颜色映射"""
            if v == '✔':
                return 'background-color: #d4edda; color: #218838'
            elif v == '⚠':
                return 'background-color: #d1ecf1; color: #0c5460'
            elif v == '✘':
                return 'background-color: #f8d7da; color: #721c24'
            elif v == '🚨':
                return 'background-color: #e6d7f3; color: #6f42c1'
            elif v == '⭐':
                return 'background-color: #fff3cd; color: #fd7e14'
            elif v == '🎁':
                return 'background-color: #d1f2eb; color: #20c997'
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
            col1, col2, col3, col4, col5, col6, col7 = st.columns(7)
            with col1:
                flag_map = {"全部": None, "一致": 1, "阈值内": 2, "不一致": 0, "异常": 3, "高质量": 4, "奖励分": 5}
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
            with col6:
                item_threshold_input = st.text_input("对比阈值", key="item_threshold_input", placeholder="3")
        
        # 获取逐题数据
        item_secret_codes = [item_secret_code_search] if item_secret_code_search and item_secret_code_search.strip() else None
        item_compare_flags = [item_flag] if item_flag is not None else None
        item_question_ids = [question_id] if question_id is not None else None
        
        # 处理自定义阈值
        try:
            custom_threshold_val = float(item_threshold_input) if item_threshold_input and item_threshold_input.strip() else None
        except ValueError:
            st.warning("输入的阈值不是有效的数字，将使用默认阈值")
            custom_threshold_val = None
        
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
                order_desc=False,
                include_global_stats=False,  # 不包含全局统计，提高性能
                custom_threshold=custom_threshold_val, # 传递自定义阈值
            )
        except Exception as e:
            st.error(f"🚨 获取逐题数据失败: {e}")
            st.write(f"📋 请求参数: comparison_type=item, page={item_page_num}, page_size={item_page_size}, custom_threshold={custom_threshold_val}")
            st.write(f"📋 筛选条件: question_ids={item_question_ids}, compare_flags={item_compare_flags}")
            return
        
        # 修复：使用筛选后的统计信息而非全局统计
        item_items = item_response.get("items", [])
        item_pagination = item_response.get("pagination", {})
        
        # 基于当前筛选结果计算统计信息
        item_stats = ComparisonUIComponents._calculate_filtered_stats(
            item_items, item_pagination, "item", question_id=question_id, compare_flag=item_flag, custom_threshold=custom_threshold_val
        )

        col1, col2, col3, col4, col5, col6, col7 = st.columns(7)
        
        with col1:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #495057; --accent-color-light: #6c757d;">
                <div class="metric-title">逐题总数</div>
                <div class="metric-value">{item_stats["total_count"]}</div>
                <div class="metric-delta" style="background: rgba(73, 80, 87, 0.1); color: #495057;">筛选结果</div>
            </div>
            """)
        
        with col2:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #28a745; --accent-color-light: #20c997;">
                <div class="metric-title">一致</div>
                <div class="metric-value">{item_stats["match_count"]}</div>
                <div class="metric-delta" style="background: rgba(40, 167, 69, 0.1); color: #28a745;">{item_stats['match_rate']:.1f}%</div>
            </div>
            """)
        
        with col3:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #0c5460; --accent-color-light: #17a2b8;">
                <div class="metric-title">阈值内</div>
                <div class="metric-value">{item_stats["threshold_count"]}</div>
                <div class="metric-delta" style="background: rgba(12, 84, 96, 0.1); color: #0c5460;">{item_stats['threshold_rate']:.1f}%</div>
            </div>
            """)
        
        with col4:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #20c997; --accent-color-light: #17a2b8;">
                <div class="metric-title">奖励分</div>
                <div class="metric-value">{item_stats.get("reward_count", 0)}</div>
                <div class="metric-delta" style="background: rgba(32, 201, 151, 0.1); color: #20c997;">{item_stats.get('reward_rate', 0.0):.1f}%</div>
            </div>
            """)
        
        with col5:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #fd7e14; --accent-color-light: #ffc107;">
                <div class="metric-title">高质量</div>
                <div class="metric-value">{item_stats.get("high_quality_count", 0)}</div>
                <div class="metric-delta" style="background: rgba(253, 126, 20, 0.1); color: #fd7e14;">{item_stats.get('high_quality_rate', 0.0):.1f}%</div>
            </div>
            """)
        
        with col6:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #dc3545; --accent-color-light: #fd7e14;">
                <div class="metric-title">不一致</div>
                <div class="metric-value">{item_stats["mismatch_count"]}</div>
                <div class="metric-delta" style="background: rgba(220, 53, 69, 0.1); color: #dc3545;">{item_stats['mismatch_rate']:.1f}%</div>
            </div>
            """)
        
        with col7:
            st.html(f"""
            <div class="metric-card" style="--accent-color: #6f42c1; --accent-color-light: #e83e8c;">
                <div class="metric-title">异常</div>
                <div class="metric-value">{item_stats["anomaly_count"]}</div>
                <div class="metric-delta" style="background: rgba(111, 66, 193, 0.1); color: #6f42c1;">{item_stats['anomaly_rate']:.1f}%</div>
            </div>
            """)

        # 逐题结果表格
        item_pagination = item_response.get("pagination", {})
        item_items = item_response.get("items", [])
        
        # 智能分页显示（与筛选条件保持一致）
        item_records = item_pagination.get('total_records', 0)
        item_pages = item_pagination.get('total_pages', 1)
        item_current_page = item_pagination.get('current_page', item_page_num)

        # 修复：添加筛选条件描述，与总分保持一致
        filter_desc = []
        if item_compare_flags:
            flag_names = {0: "不一致", 1: "一致", 2: "阈值内", 3: "异常", 4: "高质量", 5: "奖励分"}
            selected_flags = [flag_names.get(flag, "未知") for flag in item_compare_flags]
            filter_desc.extend(selected_flags)
        if question_id is not None:
            filter_desc.append(f"题目{question_id}")
        if item_secret_codes and item_secret_codes[0].strip():
            filter_desc.append(f"密号含'{item_secret_codes[0].strip()}'")
        
        filter_text = f"（{', '.join(filter_desc)}）" if filter_desc else ""
        st.write(f"共 {item_records} 条逐题记录{filter_text}")
        
        # 转换API数据为DataFrame格式
        df_item_page = pd.DataFrame([
            {
                "secret_code": item["secret_code"],
                "question_id": item["question_id"],
                "manual_score": item["manual_score"],
                "ai_score": item["ai_score"],
                "比对": get_compare_flag_display(item["compare_flag"])
            }
            for item in item_items
        ])
        
        def color_flag_map_item(v):
            """为比对标志添加颜色映射"""
            if v == '✔':
                return 'background-color: #d4edda; color: #218838'
            elif v == '⚠':
                return 'background-color: #d1ecf1; color: #0c5460'
            elif v == '✘':
                return 'background-color: #f8d7da; color: #721c24'
            elif v == '🚨':
                return 'background-color: #e6d7f3; color: #6f42c1'
            elif v == '⭐':
                return 'background-color: #fff3cd; color: #fd7e14'
            elif v == '🎁':
                return 'background-color: #d1f2eb; color: #20c997'
            return ''
        
        if not df_item_page.empty:
            styled_item = df_item_page[['secret_code', 'question_id', 'manual_score', 'ai_score', '比对']].style.map(
                color_flag_map_item, subset=['比对']
            )
            st.dataframe(styled_item, use_container_width=True, hide_index=True)
        else:
            st.info("没有符合条件的逐题对比数据")

    @staticmethod
    @st.cache_data(ttl=300, show_spinner=False)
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
            return question_options
            
        except Exception as e:
            logger.warning(f"获取试卷 {exam_id} 的题号列表失败: {e}")
            # 返回默认选项，不阻断用户操作
            return ["全部"]

    @staticmethod
    @st.cache_data(ttl=300, show_spinner=True)  # 缓存5分钟，避免频繁API调用
    def _get_cached_global_stats(exam_id: str, custom_threshold: Optional[float] = None) -> dict:
        """
        获取缓存的全局统计数据
        
        Args:
            exam_id: 试卷ID
            
        Returns:
            dict: 全局统计数据，包含新的详细统计结构
        """
        try:
            # 首先尝试调用ComparisonService获取全局统计数据（透传自定义阈值）
            global_stats = ComparisonService.get_comparison_global_stats(exam_id, custom_threshold=custom_threshold)
            
            # 确保返回完整的数据结构，即使API调用失败
            if not global_stats:
                return {
                    "total_records": 0,
                    "comparison_type_stats": {},
                    "flag_stats": {},
                    "flag_rates": {},
                    "flag_detailed_stats": {},
                    "question_stats": {},
                    "comparison_type_flag_stats": {}
                }
            
            return global_stats
            
        except Exception as e:
            logger.error(f"获取试卷 {exam_id} 的全局统计数据失败: {e}")
            # 返回空的数据结构，确保不会导致KeyError
            return {
                "total_records": 0,
                "comparison_type_stats": {},
                "flag_stats": {},
                "flag_rates": {},
                "flag_detailed_stats": {},
                "question_stats": {},
                "comparison_type_flag_stats": {}
            }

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
            flag_map = {"一致": 1, "阈值内": 2, "不一致": 0, "异常": 3, "高质量": 4, "奖励分": 5}
            compare_flag = flag_map.get(sidebar_flag_filter)
            if compare_flag is None:
                logger.warning(f"无效的比对结果筛选值: {sidebar_flag_filter}")
        
        return question_id, compare_flag

    @staticmethod
    def _calculate_filtered_stats(items: List[dict], pagination: dict, comparison_type: str, 
                                question_id: int = None, compare_flag: int = None, custom_threshold: Optional[float] = None) -> dict:
        """
        计算筛选后的统计信息
        
        Args:
            items: 当前页的数据项
            pagination: 分页信息
            comparison_type: 比较类型 ("total" 或 "item")
            question_id: 题号筛选条件
            compare_flag: 标志筛选条件
            
        Returns:
            dict: 统计信息字典
        """
        # 获取当前试卷ID
        exam_id = st.session_state.get('current_exam_id')
        
        # 如果有筛选条件，调用带筛选的API
        if question_id is not None or compare_flag is not None:
            try:
                from services.comparison_service import ComparisonService
                filtered_stats = ComparisonService.get_comparison_global_stats_with_filters(
                    exam_id, compare_flag=compare_flag, question_id=question_id, custom_threshold=custom_threshold
                )
                
                # 从筛选结果中获取对应类型的统计数据
                comparison_type_stats = filtered_stats.get("comparison_type_stats", {})
                if comparison_type == "total":
                    stats = comparison_type_stats.get("total", {})
                else:
                    stats = comparison_type_stats.get("item", {})
                
                # 构建返回结果
                result = {
                    "total_count": stats.get("total_count", 0),
                    "match_count": stats.get("match_count", 0),
                    "threshold_count": stats.get("threshold_count", 0),
                    "mismatch_count": stats.get("mismatch_count", 0),
                    "anomaly_count": stats.get("anomaly_count", 0),
                    "match_rate": stats.get("match_rate", 0.0),
                    "threshold_rate": stats.get("threshold_rate", 0.0),
                    "mismatch_rate": stats.get("mismatch_rate", 0.0),
                    "anomaly_rate": stats.get("anomaly_rate", 0.0),
                }
                
                # 逐题统计需要额外的字段
                if comparison_type == "item":
                    result.update({
                        "high_quality_count": stats.get("high_quality_count", 0),
                        "reward_count": stats.get("reward_count", 0),
                        "high_quality_rate": stats.get("high_quality_rate", 0.0),
                        "reward_rate": stats.get("reward_rate", 0.0),
                    })
                
                return result
                
            except Exception as e:
                logger.warning(f"获取筛选统计数据失败，回退到全局统计: {e}")
                # 回退到全局统计数据
        
        # 无筛选条件或API调用失败，使用缓存的全局统计数据
        cached_global_stats = ComparisonUIComponents._get_cached_global_stats(exam_id, custom_threshold=custom_threshold)
        comparison_type_stats = cached_global_stats.get("comparison_type_stats", {})
        
        if comparison_type == "total":
            stats = comparison_type_stats.get("total", {})
        else:
            stats = comparison_type_stats.get("item", {})
        
        # 构建返回结果
        result = {
            "total_count": stats.get("total_count", 0),
            "match_count": stats.get("match_count", 0),
            "threshold_count": stats.get("threshold_count", 0),
            "mismatch_count": stats.get("mismatch_count", 0),
            "anomaly_count": stats.get("anomaly_count", 0),
            "match_rate": stats.get("match_rate", 0.0),
            "threshold_rate": stats.get("threshold_rate", 0.0),
            "mismatch_rate": stats.get("mismatch_rate", 0.0),
            "anomaly_rate": stats.get("anomaly_rate", 0.0),
        }
        
        # 逐题统计需要额外的字段
        if comparison_type == "item":
            result.update({
                "high_quality_count": stats.get("high_quality_count", 0),
                "reward_count": stats.get("reward_count", 0),
                "high_quality_rate": stats.get("high_quality_rate", 0.0),
                "reward_rate": stats.get("reward_rate", 0.0),
            })
        
        return result
