"""Dashboard相关的UI组件
专门处理Dashboard界面的各种显示和交互组件
"""
from __future__ import annotations

import streamlit as st
import time
from services import AuthManager, RecognitionService, GradingService, StatsService, ExamService, TaskService
import logging

logger = logging.getLogger(__name__)



class DashboardUIComponents:
    """Dashboard相关的UI组件类"""
    
    @staticmethod
    def show_system_overview():
        """显示系统概览统计"""
        try:
            stats = StatsService.get_dashboard_overview_stats()
            # 直接用聚合后的数据
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric(label="试卷数量", value=stats.get("total_exams", 0))
            with col2:
                st.metric(label="学生总数", value=stats.get("total_students", 0))
            with col3:
                ocr_progress = stats.get("overall_ocr_progress", 0.0)
                st.metric(label="OCR进度", value=f"{ocr_progress:.1%}")
            with col4:
                grading_progress = stats.get("overall_grading_progress", 0.0)
                st.metric(label="评分进度", value=f"{grading_progress:.1%}")
            st.markdown("### 总体进度")
            col1, col2 = st.columns(2)
            with col1:
                st.markdown("**OCR识别进度**")
                st.progress(ocr_progress)
                st.caption(f"{stats.get('completed_ocr_tasks', 0)} / {stats.get('total_ocr_tasks', 0)} 个任务已完成")
            with col2:
                st.markdown("**智能评分进度**")
                st.progress(grading_progress)
                st.caption(f"{stats.get('completed_grading_tasks', 0)} / {stats.get('total_grading_tasks', 0)} 个任务已完成")
            if stats.get("exams"):
                st.markdown("### 试卷详细统计")
                exam_stats = []
                for exam in stats["exams"]:
                    exam_stats.append({
                        "试卷名称": exam.get("exam_name", "未知"),
                        "学生数": exam.get("total_students", 0),
                        "题目数": exam.get("total_questions", 0),
                        "OCR进度": f"{exam.get('ocr_progress', 0):.1%}",
                        "评分进度": f"{exam.get('grading_progress', 0):.1%}",
                    })
                st.dataframe(exam_stats, use_container_width=True)
        except Exception as e:
            st.error(f"获取系统概览失败: {str(e)}")
    
    
    
    @staticmethod
    def show_quick_stats():
        """显示快速统计"""
        try:
            stats = StatsService.get_quick_stats()
            st.markdown("### 快速统计")
            col1, col2, col3 = st.columns(3)
            with col1:
                st.markdown("#### 📊 任务统计")
                st.metric("OCR任务", f"{stats['completed_ocr_tasks']}/{stats['total_ocr_tasks']}")
                st.metric("评分任务", f"{stats['completed_grading_tasks']}/{stats['total_grading_tasks']}")
                total_tasks = stats['total_ocr_tasks'] + stats['total_grading_tasks']
                completed_tasks = stats['completed_ocr_tasks'] + stats['completed_grading_tasks']
                if total_tasks > 0:
                    completion_rate = completed_tasks / total_tasks
                    st.metric("完成率", f"{completion_rate:.1%}")
            overview_data = stats['overview_data']
            with col2:
                st.markdown("#### 📈 活动统计")
                recent_count = overview_data.get("recent_activity_count", 0)
                st.metric("24小时活动", recent_count)
                exam_count = overview_data.get("total_exams", 0)
                student_count = overview_data.get("total_students", 0)
                st.metric("试卷数量", exam_count)
                st.metric("学生总数", student_count)
            with col3:
                st.markdown("#### 🎯 平均进度")
                if overview_data.get("exams"):
                    avg_ocr_progress = sum(exam.get("ocr_progress", 0) for exam in overview_data["exams"]) / len(overview_data["exams"])
                    avg_grading_progress = sum(exam.get("grading_progress", 0) for exam in overview_data["exams"]) / len(overview_data["exams"])
                    avg_overall_progress = (avg_ocr_progress + avg_grading_progress) / 2
                    st.metric("OCR进度", f"{avg_ocr_progress:.1%}")
                    st.metric("评分进度", f"{avg_grading_progress:.1%}")
                    st.metric("整体进度", f"{avg_overall_progress:.1%}")
                else:
                    st.info("暂无试卷数据")
        
        except Exception as e:
            st.error(f"获取快速统计失败: {str(e)}")
    
    @staticmethod
    def show_batch_operations():
        """显示任务管理面板 - 包含批量操作和任务管理功能"""
        
        # 上半部分：批量操作
        DashboardUIComponents._show_batch_operations_section()
        
        # 下半部分：任务列表
        st.divider()
        DashboardUIComponents._show_task_management_section()
    
    @staticmethod
    def _show_batch_operations_section():
        """显示批量操作区域"""
        st.markdown("#### ⚡ 批量操作")
        
        try:
            # 显示状态消息
            if st.session_state.get('dashboard_error_message'):
                st.error(st.session_state.dashboard_error_message)
                st.session_state.dashboard_error_message = None
                
            if st.session_state.get('dashboard_success_message'):
                st.success(st.session_state.dashboard_success_message)
                st.session_state.dashboard_success_message = None
                
            if st.session_state.get('dashboard_warning_message'):
                st.warning(st.session_state.dashboard_warning_message)
                st.session_state.dashboard_warning_message = None
            
            # 获取试卷列表
            exams = ExamService.list_exams()
            
            if not exams:
                st.warning("🚫 暂无可用试卷。请先在试卷录入页面添加试卷。")
                return
            
            # 试卷选择
            exam_options = {f"{exam.get('name', exam.get('exam_id', 'unknown'))}": exam.get("exam_id", "unknown") for exam in exams}
            selected_exam_name = st.selectbox("选择试卷", list(exam_options.keys()), key="batch_exam_selector")
            selected_exam_id = exam_options[selected_exam_name]
            
            # 获取试卷详细信息
            exam_paper = ExamService.get_exam_paper(selected_exam_id)
            students = ExamService.list_students(selected_exam_id)
            stats = ExamService.get_batch_operation_stats(selected_exam_id)
            # 显示试卷基本信息
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("学生数量", stats["student_count"])
            with col2:
                st.metric("题目数量", stats["question_count"])
            with col3:
                st.metric("总任务数", stats["total_tasks"])
            
            
            # 批量操作区域 - OCR和评分并排显示
            st.markdown("---")
            
            # 题目选择器（在批量操作前添加）
            st.markdown("#### 🎯 题目筛选（可选）")
            question_options = {"全部题目": None}
            if exam_paper:
                # exam_paper 是字典格式，需要正确获取 questions
                questions = exam_paper.get('questions', []) if isinstance(exam_paper, dict) else getattr(exam_paper, 'questions', [])
                if questions:
                    for question in questions:
                        # question 也是字典格式
                        question_id = question.get('id') if isinstance(question, dict) else getattr(question, 'id', None)
                        if question_id is not None:
                            question_options[f"题目 {question_id}"] = question_id
            
            selected_question_name = st.selectbox(
                "选择要处理的题目", 
                list(question_options.keys()),
                index=0,  # 默认选择"全部题目"
                help="选择特定题目进行批量处理，或选择'全部题目'处理所有题目",
                key="batch_question_selector"
            )
            selected_question_id = question_options[selected_question_name]
            
            if selected_question_id:
                st.info(f"🎯 当前筛选：仅处理题目 {selected_question_id}")
            else:
                st.info("🎯 当前筛选：处理全部题目")
            
            # 创建两列布局：OCR和评分
            ocr_col, grade_col = st.columns(2)
            
            # OCR识别配置
            with ocr_col:
                st.markdown("### 🔍 OCR识别")
                
                # OCR模式选择
                ocr_mode = st.selectbox(
                    "选择OCR模式", 
                    ["local", "remote", "api"],
                    index=0,  # 默认选择local
                    help="local: 本地GPU模式，remote: 远程服务器，api: 云端API",
                    key="ocr_mode_selector"
                )
                recognition_model_dashboard = st.selectbox(
                    "识别模型",
                    ["混合识别", "手写专用", "公式专用", "复杂版面专用"],
                    index=0,
                    key="recognition_model_selector_dashboard"
                )
                st.session_state["recognition_model_display_dashboard"] = recognition_model_dashboard
                
                # 显示模式说明
                mode_descriptions = {
                    "local": "使用本地GPU进行OCR识别（速度快，需要GPU）",
                    "remote": "使用远程服务器进行OCR识别（稳定性好）",
                    "api": "使用云端API进行OCR识别（无需本地资源）"
                }
                st.caption(f"💡 {mode_descriptions[ocr_mode]}")
                
                # OCR启动按钮
                if st.button("🚀 启动批量识别", key="start_batch_ocr", use_container_width=True):
                    try:
                        current_user_id = AuthManager.get_current_user_id()
                        logger.info(f"用户{current_user_id}启动批量OCR exam_id={selected_exam_id}, mode={ocr_mode}, question_id={selected_question_id}")
                        
                        # 调用批量识别服务，传递question_id参数
                        result = RecognitionService.trigger_batch_recognition(
                            exam_id=selected_exam_id,
                            mode=ocr_mode,
                            user_id=current_user_id,
                            question_id=selected_question_id
                        )
                        
                        # 获取task_id
                        task_id = result.get('task_id')
                        if task_id:
                            st.success(f"✅ OCR任务已启动，任务ID: {task_id}")
                            st.info("📋 任务已在后台运行，请查看下方任务列表")
                            
                            # 设置session state来指示需要高亮显示新任务
                            st.session_state['last_created_task_id'] = task_id
                            st.session_state['last_created_task_type'] = 'ocr_batch'
                            
                            # 不强制刷新，让用户看到成功消息
                        else:
                            st.warning("⚠️ 未获取到任务ID")
                            
                    except Exception as e:
                        logger.info(f"批量识别异常: {e}")
                        st.error(f"❌ 批量识别失败: {e}")
                        import traceback
                        st.code(traceback.format_exc())
            
            # 批量评分配置
            with grade_col:
                st.markdown("### 📝 批量评分")
                
                # 评分模式选择
                grade_mode = st.selectbox(
                    "选择评分模式", 
                    ["local", "remote", "api"],
                    index=0,  # 默认选择local
                    help="local: 本地GPU模式，remote: 远程服务器，api: 云端API",
                    key="grade_mode_selector"
                )
                grade_model_dashboard = st.selectbox(
                    "阅卷模型",
                    ["过程增强模型", "通用模型"],
                    index=0,
                    key="grade_model_selector_dashboard"
                )
                st.session_state["grade_model_display_dashboard"] = grade_model_dashboard   
                st.caption(f"💡 当前评分模式: {grade_mode}")             
                use_multi_agent = st.checkbox("启用多智能体深度阅卷", value=False)
                # 评分启动按钮
                if st.button("🚀 启动批量评分", key="start_batch_grade", use_container_width=True):
                    try:
                        current_user_id = AuthManager.get_current_user_id()
                        logger.info(f"用户{current_user_id}启动批量评分 exam_id={selected_exam_id}, mode={grade_mode}, question_id={selected_question_id}, use_multi_agent={use_multi_agent}")
                        
                        # 使用异步API调用，传递question_id参数
                        result = GradingService.trigger_batch_grading(
                                exam_id=selected_exam_id,
                                mode=grade_mode,
                                user_id=current_user_id,
                                question_id=selected_question_id,
                                use_multi_agent=use_multi_agent
                        )
                        
                        # 获取task_id
                        task_id = result.get('task_id')
                        if task_id:
                            st.success(f"✅ 评分任务已启动，任务ID: {task_id}")
                            st.info("📋 任务已在后台运行，请查看下方任务列表")
                            
                            # 设置session state来指示需要高亮显示新任务
                            st.session_state['last_created_task_id'] = task_id
                            st.session_state['last_created_task_type'] = 'grade_batch'
                            
                            # 不强制刷新，让用户看到成功消息
                        else:
                            st.warning("⚠️ 未获取到任务ID")
                    except Exception as e:
                        logger.info(f"批量评分异常: {e}")
                        st.error(f"❌ 批量评分失败: {e}")
                        import traceback
                        st.code(traceback.format_exc())
            
            
        except Exception as e:
            st.error(f"加载操作面板失败: {e}")
            with st.expander("🔍 详细错误信息"):
                st.code(str(e))

    @staticmethod
    def show_grading_status(selected_exam_id: str = None):
        """显示阅卷情况统计"""
        try:
            # 如果没有传入试卷ID，使用全局选择器
            if selected_exam_id is None:
                from ui.global_components import GlobalUIComponents
                selected_exam_id = GlobalUIComponents.create_global_exam_selector(
                    label="选择试卷",
                    key="grading_status_exam_selector"
                )
                if not selected_exam_id:
                    st.warning("请先选择试卷")
                    return
            
            # 获取阅卷情况统计
            gstats = GradingService.get_grading_status_stats(selected_exam_id)
            
            if not gstats:
                st.warning("该试卷暂无阅卷数据")
                return
            
            # 显示基础统计信息
            st.markdown("### 📊 基础统计")
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                st.metric("学生总数", gstats.get("student_count", 0))
            with col2:
                st.metric("已评分学生", gstats.get("graded_student_count", 0))
            with col3:
                completion_rate = gstats.get("grading_completion_rate", 0)
                st.metric("评分完成率", f"{completion_rate}%")
            with col4:
                total_score = gstats.get("total_score", 0)
                st.metric("试卷总分", total_score)
            
            # 分数统计
            st.markdown("### 📈 分数统计")
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                avg_score = gstats.get("avg_score", 0)
                st.metric("平均分", f"{avg_score:.1f}")
            with col2:
                max_score = gstats.get("max_score", 0)
                st.metric("最高分", f"{max_score:.1f}")
            with col3:
                min_score = gstats.get("min_score", 0)
                st.metric("最低分", f"{min_score:.1f}")
            with col4:
                pass_rate = gstats.get("pass_rate", 0)
                st.metric("及格率", f"{pass_rate}%")
            
            # 分数分布图表
            st.markdown("### 📊 分数分布")
            score_distribution = gstats.get("score_distribution_grouped", [])
            
            if score_distribution:
                # 创建饼图和直方图数据
                import plotly.express as px
                import pandas as pd
                # 将英文列名改为中文
                df = pd.DataFrame(score_distribution)
                df = df.rename(columns={
                    'count': '人数',
                    'range': '分数区间',
                    'percentage': '百分比'
                })
                # 饼图
                fig_pie = px.pie(
                    df, 
                    values='人数', 
                    names='分数区间',
                    title=f"{gstats.get('exam_name', '试卷')} - 分数分布（饼图）",
                    hover_data=['百分比'],
                    color_discrete_sequence=px.colors.qualitative.Set2
                )
                fig_pie.update_traces(textposition='inside', textinfo='percent+label')
                st.plotly_chart(fig_pie, use_container_width=True)
                # 直方图（分数区间颜色区分，顶部数字完整显示）
                # 确保分数区间正确排序和显示
                df_sorted = df.copy()
                
                # 使用更简单的排序方法
                def custom_sort(x):
                    if x == "0":
                        return 0
                    else:
                        return int(x.split('-')[0])
                
                # 按自定义排序重新排列数据
                df_sorted = df_sorted.sort_values('分数区间', key=lambda x: x.map(custom_sort))
                
                # 重置索引确保plotly能正确处理
                df_sorted = df_sorted.reset_index(drop=True)
                
                # 确保分数区间是字符串类型
                df_sorted['分数区间'] = df_sorted['分数区间'].astype(str)
                
                fig_bar = px.bar(
                    df_sorted,
                    x='分数区间',
                    y='人数',
                    text='人数',
                    title=f"{gstats.get('exam_name', '试卷')} - 分数分布（直方图）",
                    labels={'分数区间': '分数区间', '人数': '人数'},
                    color='分数区间',
                    color_discrete_sequence=px.colors.qualitative.Set2
                )
                
                # 强制x轴按分类显示，而不是数值
                fig_bar.update_xaxes(
                    type='category',
                    categoryorder='array', 
                    categoryarray=df_sorted['分数区间'].tolist()
                )
                
                fig_bar.update_traces(textposition='outside', textfont_size=14)
                max_y = df_sorted['人数'].max()
                fig_bar.update_yaxes(range=[0, max_y * 1.15])
                fig_bar.update_layout(
                    xaxis_title="分数区间",
                    yaxis_title="人数",
                    height=350,
                    margin=dict(l=40, r=40, t=60, b=40),
                    showlegend=False
                )
                st.plotly_chart(fig_bar, use_container_width=True)
                # 分数分布详细表格（恢复原表格）
                with st.expander("查看详细分数分布"):
                    st.dataframe(df, use_container_width=True)
            else:
                st.info("暂无分数分布数据")

            st.divider()

            st.markdown("### 📝 题目平均分")
            question_difficulty = gstats.get("question_difficulty_grouped", [])
            if question_difficulty:
                difficulty_data = []
                for q in question_difficulty:
                    difficulty_data.append({
                        "题目编号": q["question_id"],
                        "平均分": f"{q['avg_score']:.2f}",
                        "已评分人数": q["graded_count"],
                        "难度等级": "困难" if q['avg_score'] < 60 else "中等" if q['avg_score'] < 80 else "简单"
                    })
                st.dataframe(difficulty_data, use_container_width=True)
            else:
                st.info("暂无题目难度数据")

            st.divider()
            # 学生排名
            st.markdown("### 🏆 学生排名（前20名）")
            top_students = gstats.get("top_students_ranked", [])
            if top_students:
                rank_data = []
                for i, student in enumerate(top_students, 1):
                    rank_data.append({
                        "排名": i,
                        "学生密号": student["secret_code"],
                        "总分": student["total_score"]
                    })
                st.dataframe(rank_data, use_container_width=True)
            else:
                st.info("暂无排名数据")

            # 明细区间选择与查看按钮
            st.markdown("### 📋 分数区间明细查看")
            score_ranges = df['分数区间'].tolist()
            selected_range = st.selectbox("选择分数区间", score_ranges, key="score_range_select")
            page_size = st.selectbox("每页显示人数", [10, 20, 50, 100], index=1, key="score_range_page_size")
            if st.button("查看该区间学生明细", key="show_score_range_detail_btn"):
                st.session_state['show_score_range_detail_flag'] = True
                st.session_state['score_range_detail_selected'] = selected_range
                st.session_state['score_range_detail_page'] = 1
                st.session_state['score_range_page_size_val'] = page_size

            if st.session_state.get('show_score_range_detail_flag', False):
                st.markdown("---")
                st.markdown(f"#### 分数区间 {st.session_state['score_range_detail_selected']} 学生明细")
                page = st.session_state.get('score_range_detail_page', 1)
                page_size = st.session_state.get('score_range_page_size_val', 20)
                detail = GradingService.get_score_range_detail(
                    selected_exam_id,
                    st.session_state['score_range_detail_selected'],
                    page,
                    page_size
                )
                st.markdown(f"共 {detail['total']} 人，当前第 {detail['page']}/{detail['total_pages']} 页")
                st.dataframe(detail['students'], use_container_width=True)
                col_prev, col_next, col_close = st.columns([1,1,2])
                with col_prev:
                    if detail['page'] > 1 and st.button("上一页", key="score_range_prev_btn"):
                        st.session_state['score_range_detail_page'] = detail['page'] - 1
                with col_next:
                    if detail['page'] < detail['total_pages'] and st.button("下一页", key="score_range_next_btn"):
                        st.session_state['score_range_detail_page'] = detail['page'] + 1
                with col_close:
                    if st.button("关闭明细", key="score_range_close_btn"):
                        st.session_state['show_score_range_detail_flag'] = False
                        st.session_state['score_range_detail_selected'] = None
                        st.session_state['score_range_detail_page'] = 1
                        st.session_state['score_range_page_size_val'] = 20


        except Exception as e:
            st.error(f"获取阅卷情况失败: {e}")
            logger.error(f"获取阅卷情况失败: {e}", exc_info=True)

    @staticmethod
    def _show_task_management_section():
        """显示任务管理区域"""
        st.markdown("#### 📋 任务列表")
        
        # 检查是否有新创建的任务需要高亮显示
        last_created_task_id = st.session_state.get('last_created_task_id')
        last_created_task_type = st.session_state.get('last_created_task_type')
        
        if last_created_task_id:
            task_type_name = "OCR识别" if last_created_task_type == 'ocr_batch' else "批量评分"
            st.success(f"🎉 新的{task_type_name}任务已创建！任务ID: {last_created_task_id}")
            # 不清除session state，让高亮效果持续显示
        
        # 任务管理控制区域
        col1, col2, col3 = st.columns([1, 1, 2])
        
        with col1:
            # 自动刷新设置
            auto_refresh = st.checkbox("🔄 自动刷新", value=False, key="auto_refresh_tasks")
        
        with col2:
            # 清理无效任务按钮
            if st.button("🧹 清理无效任务", key="cleanup_invalid_tasks", help="清理pending状态但长时间未启动的任务"):
                try:
                    result = TaskService.cleanup_invalid_tasks(max_pending_time=300)  # 5分钟
                    cleaned_count = result.get("cleaned_count", 0)
                    if cleaned_count > 0:
                        st.success(f"✅ 清理了 {cleaned_count} 个无效任务")
                    else:
                        st.info("ℹ️ 没有需要清理的无效任务")
                    st.rerun()
                except Exception as e:
                    st.error(f"❌ 清理失败: {e}")
        
        with col3:
            # 清理已完成任务按钮
            if st.button("🗑️ 清理已完成任务", key="cleanup_completed_tasks", help="清理已完成、失败或取消的任务"):
                try:
                    if TaskService.cleanup_completed_tasks():
                        st.success("✅ 已完成任务清理完成")
                    else:
                        st.error("❌ 清理失败")
                    st.rerun()
                except Exception as e:
                    st.error(f"❌ 清理失败: {e}")
        
        try:
            # 获取任务列表
            tasks_response = TaskService.list_tasks(limit=50)
            tasks = tasks_response.get("tasks", [])
            total = tasks_response.get("total", 0)
            
            if not tasks:
                st.info("暂无任务")
                return
            
            # 显示任务统计
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                running_tasks = len([t for t in tasks if t.get("status") == "running"])
                st.metric("运行中", running_tasks)
            with col2:
                paused_tasks = len([t for t in tasks if t.get("status") == "paused"])
                st.metric("已暂停", paused_tasks)
            with col3:
                completed_tasks = len([t for t in tasks if t.get("status") == "completed"])
                st.metric("已完成", completed_tasks)
            with col4:
                failed_tasks = len([t for t in tasks if t.get("status") == "failed"])
                st.metric("失败", failed_tasks)
            
            
            # 任务列表
            st.markdown("#### 任务详情")
            
            # 实时更新容器
            task_container = st.container()
            
            with task_container:
                # 为每个任务创建卡片
                for i, task in enumerate(tasks):
                    with st.container():
                        # 检查是否是新创建的任务
                        is_new_task = (last_created_task_id and 
                                     task.get('task_id') == last_created_task_id)
                        
                        # 任务卡片样式 - 新任务使用特殊样式
                        if is_new_task:
                            card_style = """
                            <div style="
                                border: 3px solid #28a745;
                                border-radius: 10px;
                                padding: 20px;
                                margin: 15px 0;
                                background: linear-gradient(135deg, #d4edda 0%, #c3e6cb 100%);
                                box-shadow: 0 6px 12px rgba(40, 167, 69, 0.4);
                                position: relative;
                            ">
                            <div style="
                                position: absolute;
                                top: -10px;
                                left: 20px;
                                background: #28a745;
                                color: white;
                                padding: 5px 15px;
                                border-radius: 15px;
                                font-size: 12px;
                                font-weight: bold;
                            ">🎉 新任务</div>
                            """
                        else:
                            status = task.get('status', 'unknown')
                            if status == 'completed':
                                bg_color = '#e8f5e8'
                                border_color = '#28a745'
                            elif status == 'running':
                                bg_color = '#fff3cd'
                                border_color = '#ffc107'
                            elif status == 'failed':
                                bg_color = '#f8d7da'
                                border_color = '#dc3545'
                            elif status == 'paused':
                                bg_color = '#d1ecf1'
                                border_color = '#17a2b8'
                            elif status == 'pending':
                                bg_color = '#f8f9fa'
                                border_color = '#6c757d'
                            else:
                                bg_color = '#f8f9fa'
                                border_color = '#6c757d'
                            
                            card_style = f"""
                            <div style="
                                border: 2px solid {border_color};
                                border-radius: 8px;
                                padding: 15px;
                                margin: 10px 0;
                                background-color: {bg_color};
                                box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
                            ">
                            """
                        
                        # 使用st.html渲染卡片样式
                        st.html(card_style)
                        
                        # 任务基本信息
                        col1, col2, col3 = st.columns([2, 1, 1])
                        
                        with col1:
                            st.markdown(f"**任务ID:** {task.get('task_id', 'N/A')}")
                            st.markdown(f"**类型:** {task.get('task_type', 'N/A')}")
                            st.markdown(f"**状态:** {task.get('status', 'N/A')}")
                        
                        with col2:
                            # 进度信息
                            percentage = task.get('percentage', 0)
                            st.markdown(f"**进度:** {percentage:.1f}%")
                            st.markdown(f"**成功:** {task.get('success_count', 0)}")
                            st.markdown(f"**失败:** {task.get('failed_count', 0)}")
                        
                        with col3:
                            # 任务控制按钮
                            task_id = task.get('task_id')
                            status = task.get('status')
                            
                            if status == "running":
                                col_pause, col_cancel = st.columns(2)
                                with col_pause:
                                    if st.button("⏸️ 暂停", key=f"pause_{task_id}", use_container_width=True):
                                        if TaskService.pause_task(task_id):
                                            st.success("任务已暂停")
                                            st.rerun()
                                        else:
                                            st.error("暂停失败")
                                with col_cancel:
                                    if st.button("🛑 取消", key=f"cancel_{task_id}", use_container_width=True):
                                        if TaskService.cancel_task(task_id):
                                            st.success("任务已取消")
                                            st.rerun()
                                        else:
                                            st.error("取消失败")
                            
                            elif status == "paused":
                                col_resume, col_cancel = st.columns(2)
                                with col_resume:
                                    if st.button("▶️ 恢复", key=f"resume_{task_id}", use_container_width=True):
                                        if TaskService.resume_task(task_id):
                                            st.success("任务已恢复")
                                            st.rerun()
                                        else:
                                            st.error("恢复失败")
                                with col_cancel:
                                    if st.button("🛑 取消", key=f"cancel_{task_id}", use_container_width=True):
                                        if TaskService.cancel_task(task_id):
                                            st.success("任务已取消")
                                            st.rerun()
                                        else:
                                            st.error("取消失败")
                            
                            elif status in ["completed", "failed", "cancelled"]:
                                st.markdown("**已完成**")
                            
                            elif status == "pending":
                                col_force_cancel, col_delete = st.columns(2)
                                with col_force_cancel:
                                    if st.button("🛑 强制取消", key=f"force_cancel_{task_id}", use_container_width=True):
                                        if TaskService.cancel_task(task_id, force=True):
                                            st.success("任务已强制取消")
                                            st.rerun()
                                        else:
                                            st.error("强制取消失败")
                                with col_delete:
                                    if st.button("🗑️ 删除", key=f"delete_{task_id}", use_container_width=True):
                                        if TaskService.delete_task(task_id):
                                            st.success("任务已删除")
                                            st.rerun()
                                        else:
                                            st.error("删除失败")
                        
                        # 任务详细信息
                        with st.expander("查看详细信息"):
                            st.json(task)
                        
                        # 关闭卡片div
                        st.html("</div>")
            
            # 手动刷新按钮
            col1, col2 = st.columns([1, 3])
            with col1:
                if st.button("🔄 刷新任务列表", key="refresh_tasks"):
                    st.rerun()
            
            # 自动刷新逻辑
            if auto_refresh:
                # 使用Streamlit的自动刷新功能
                import time
                time.sleep(3)  # 等待3秒
                st.rerun()  # 重新运行应用
            
            st.markdown("### 💡 使用说明")
            with st.expander("点击查看详细说明"):
                st.markdown("""
                **任务管理说明**：
                1. **清理无效任务**: 清理pending状态但长时间未启动的任务
                2. **清理已完成任务**: 清理已完成、失败或取消的任务
                3. **任务控制**: 可以暂停、恢复、取消正在运行的任务
                4. **强制取消**: 对于pending状态的任务，可以强制取消
                
                **注意事项**：
                - 无效任务通常是由于后台任务启动失败导致的
                - 建议定期清理无效任务以保持系统整洁
                - 强制取消会立即停止任务，但可能不会立即生效
                """)
                
        except Exception as e:
            st.error(f"获取任务列表失败: {e}")
            logger.error(f"获取任务列表失败: {e}", exc_info=True)






