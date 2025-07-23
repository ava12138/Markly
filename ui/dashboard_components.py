"""Dashboard相关的UI组件
专门处理Dashboard界面的各种显示和交互组件
"""
from __future__ import annotations

import streamlit as st
import time
from typing import Dict, Any, List, Optional
from utils.api_client import api_client
from pathlib import Path
from utils.auth_manager import auth_manager
import logging
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError

logger = logging.getLogger(__name__)


class DashboardUIComponents:
    """Dashboard相关的UI组件类"""
    
    @staticmethod
    def show_system_overview():
        """显示系统概览统计"""
        try:
            overview_data = api_client.get_system_overview()
            
            # 📋 重新计算任务数 - 修正逻辑
            # OCR任务数 = 学生数 × 题目数，评分任务数 = 学生数
            total_ocr_tasks_corrected = 0
            total_grading_tasks_corrected = 0
            completed_ocr_tasks_corrected = 0
            completed_grading_tasks_corrected = 0
            
            # 遍历所有试卷重新计算
            if overview_data.get("exams"):
                for exam in overview_data["exams"]:
                    students_count = exam.get("total_students", 0)
                    questions_count = exam.get("total_questions", 0)
                    
                    # OCR任务数 = 学生数 × 题目数
                    exam_ocr_tasks = students_count * questions_count
                    total_ocr_tasks_corrected += exam_ocr_tasks
                    
                    # 评分任务数 = 学生数
                    total_grading_tasks_corrected += students_count
                    
                    # 按比例计算已完成任务数
                    ocr_progress = exam.get("ocr_progress", 0.0)
                    grading_progress = exam.get("grading_progress", 0.0)
                    
                    completed_ocr_tasks_corrected += int(exam_ocr_tasks * ocr_progress)
                    completed_grading_tasks_corrected += int(students_count * grading_progress)
            
            # 重新计算整体进度
            ocr_progress_corrected = (completed_ocr_tasks_corrected / total_ocr_tasks_corrected) if total_ocr_tasks_corrected > 0 else 0.0
            grading_progress_corrected = (completed_grading_tasks_corrected / total_grading_tasks_corrected) if total_grading_tasks_corrected > 0 else 0.0
            
            # 使用修正后的数据
            overview_data["total_ocr_tasks"] = total_ocr_tasks_corrected
            overview_data["total_grading_tasks"] = total_grading_tasks_corrected
            overview_data["completed_ocr_tasks"] = completed_ocr_tasks_corrected
            overview_data["completed_grading_tasks"] = completed_grading_tasks_corrected
            overview_data["overall_ocr_progress"] = ocr_progress_corrected
            overview_data["overall_grading_progress"] = grading_progress_corrected
            
            # 顶部统计卡片
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                st.metric(
                    label="试卷数量",
                    value=overview_data.get("total_exams", 0),
                    delta=None
                )
            
            with col2:
                st.metric(
                    label="学生总数",
                    value=overview_data.get("total_students", 0),
                    delta=None
                )
            
            with col3:
                ocr_progress = overview_data.get("overall_ocr_progress", 0.0)
                st.metric(
                    label="OCR进度",
                    value=f"{ocr_progress:.1%}",
                    delta=None
                )
            
            with col4:
                grading_progress = overview_data.get("overall_grading_progress", 0.0)
                st.metric(
                    label="评分进度",
                    value=f"{grading_progress:.1%}",
                    delta=None
                )
            
            # 进度条显示
            st.markdown("### 总体进度")
            col1, col2 = st.columns(2)
            
            with col1:
                st.markdown("**OCR识别进度**")
                st.progress(ocr_progress)
                st.caption(f"{overview_data.get('completed_ocr_tasks', 0)} / {overview_data.get('total_ocr_tasks', 0)} 个任务已完成")
            
            with col2:
                st.markdown("**智能评分进度**")
                st.progress(grading_progress)
                st.caption(f"{overview_data.get('completed_grading_tasks', 0)} / {overview_data.get('total_grading_tasks', 0)} 个任务已完成")
            
            # 试卷详细统计
            if overview_data.get("exams"):
                st.markdown("### 试卷详细统计")
                
                # 创建表格数据
                exam_stats = []
                for exam in overview_data["exams"]:
                    exam_stats.append({
                        "试卷名称": exam.get("exam_name", "未知"),
                        "学生数": exam.get("total_students", 0),
                        "题目数": exam.get("total_questions", 0),
                        "OCR进度": f"{exam.get('ocr_progress', 0):.1%}",
                        "评分进度": f"{exam.get('grading_progress', 0):.1%}",
                        "平均分": f"{exam.get('avg_score', 0):.1f}" if exam.get('avg_score') is not None else "暂无",
                    })
                
                st.dataframe(exam_stats, use_container_width=True)
            
            # 最近活动统计和快速操作
            recent_count = overview_data.get("recent_activity_count", 0)
            
            col1, col2 = st.columns([2, 1])
            with col1:
                st.markdown(f"### 最近活动 ({recent_count} 项)")
            with col2:
                if st.button("🔄 刷新数据", key="overview_refresh"):
                    st.session_state.dashboard_stats_cache = None
                    st.rerun()
            
        except Exception as e:
            st.error(f"获取系统概览失败: {str(e)}")
    
    
    
    @staticmethod
    def show_quick_stats():
        """显示快速统计"""
        try:
            overview_data = api_client.get_system_overview()
        # 📋 注意：OCR任务数应该是学生数×题目数，评分任务数应该是学生数
        # 当前显示的是后端API返回的数据，需要后端API进行相应调整
            
            st.markdown("### 快速统计")
            
            # 改进的快速统计布局
            col1, col2, col3 = st.columns(3)
            
            with col1:
                st.markdown("#### 📊 任务统计")
                # 📋 重新计算任务数 - 与系统概览保持一致
                total_ocr_tasks = 0
                total_grading_tasks = 0
                completed_ocr_tasks = 0
                completed_grading_tasks = 0
                
                # 遍历所有试卷重新计算
                if overview_data.get("exams"):
                    for exam in overview_data["exams"]:
                        students_count = exam.get("total_students", 0)
                        questions_count = exam.get("total_questions", 0)
                        
                        # OCR任务数 = 学生数 × 题目数
                        exam_ocr_tasks = students_count * questions_count
                        total_ocr_tasks += exam_ocr_tasks
                        
                        # 评分任务数 = 学生数
                        total_grading_tasks += students_count
                        
                        # 按比例计算已完成任务数
                        ocr_progress = exam.get("ocr_progress", 0.0)
                        grading_progress = exam.get("grading_progress", 0.0)
                        
                        completed_ocr_tasks += int(exam_ocr_tasks * ocr_progress)
                        completed_grading_tasks += int(students_count * grading_progress)
                
                st.metric("OCR任务", f"{completed_ocr_tasks}/{total_ocr_tasks}")
                st.metric("评分任务", f"{completed_grading_tasks}/{total_grading_tasks}")
                
                # 总体完成率
                total_tasks = total_ocr_tasks + total_grading_tasks
                completed_tasks = completed_ocr_tasks + completed_grading_tasks
                if total_tasks > 0:
                    completion_rate = completed_tasks / total_tasks
                    st.metric("完成率", f"{completion_rate:.1%}")
            
            with col2:
                st.markdown("#### 📈 活动统计")
                recent_count = overview_data.get("recent_activity_count", 0)
                st.metric("24小时活动", recent_count)
                
                # 试卷统计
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
    def create_dashboard_sidebar():
        """创建Dashboard专用侧边栏"""
        with st.sidebar:
            st.markdown("## 📊 Dashboard 控制面板")
            
            # 快速操作
            st.markdown("### ⚡ 快速操作")
            
            if st.button("🔄 刷新数据", key="sidebar_refresh", use_container_width=True):
                # 清除缓存并刷新
                st.session_state.dashboard_stats_cache = None
                st.session_state.dashboard_activity_cache = None
                st.rerun()
            
            # 显示设置
            st.markdown("### ⚙️ 显示设置")
            
            # 自动刷新设置
            auto_refresh = st.checkbox(
                "启用自动刷新", 
                value=st.session_state.stats_auto_refresh,
                key="auto_refresh_toggle"
            )
            if auto_refresh != st.session_state.stats_auto_refresh:
                st.session_state.stats_auto_refresh = auto_refresh
            
            # 刷新间隔设置（仅在自动刷新启用时显示）
            if auto_refresh:
                refresh_interval = st.selectbox(
                    "刷新间隔(秒)",
                    [10, 30, 60, 120],
                    index=1,  # 默认30秒
                    key="refresh_interval_selector"
                )
                st.session_state.dashboard_refresh_interval = refresh_interval
            
            # 详细视图设置
            detailed_view = st.checkbox(
                "启用详细视图", 
                value=st.session_state.detailed_view_enabled,
                key="detailed_view_toggle"
            )
            st.session_state.detailed_view_enabled = detailed_view
            
            # 帮助信息
            st.markdown("---")
            st.markdown("### ❓ 帮助")
            with st.expander("使用说明"):
                st.markdown("""
                **批量操作说明**:
                1. 选择要处理的试卷
                2. 选择合适的OCR/评分模式
                3. 点击开始按钮启动批量任务
                4. 在进度监控区域查看实时进度
                
                **注意事项**:
                - 批量操作期间请勿关闭浏览器
                - 如需停止任务，请点击停止按钮
                - 建议先进行小规模测试
                                 """)
            
            # 显示最后更新时间
            st.markdown("---")
            st.caption(f"📅 最后更新: {time.strftime('%H:%M:%S')}") 



    @staticmethod
    def show_batch_operations():
        """显示简化的批量操作面板 - 仅包含启动和停止按钮"""
        st.markdown("### 📋 批量操作")
        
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
            exams = api_client.list_exams()
            
            if not exams:
                st.warning("🚫 暂无可用试卷。请先在试卷录入页面添加试卷。")
                return
            
            # 试卷选择
            exam_options = {f"{exam.get('name', exam.get('exam_id', 'unknown'))}": exam.get("exam_id", "unknown") for exam in exams}
            selected_exam_name = st.selectbox("选择试卷", list(exam_options.keys()), key="batch_exam_selector")
            selected_exam_id = exam_options[selected_exam_name]
            
            # 获取试卷详细信息
            exam_paper = api_client.get_exam_paper(selected_exam_id)
            students = api_client.list_students(selected_exam_id)
            
            if not students:
                st.warning("该试卷暂无学生数据")
                return
                
            # 显示试卷基本信息
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("学生数量", len(students))
            with col2:
                questions = exam_paper.get('questions', []) if isinstance(exam_paper, dict) else exam_paper.questions
                st.metric("题目数量", len(questions))
            with col3:
                total_tasks = len(students) * len(questions)
                st.metric("总任务数", total_tasks)
            
            
            # OCR识别配置和按钮
            st.markdown("---")
            st.markdown("### 🔍 OCR识别配置")
            
            # 创建两列布局
            col1, col2 = st.columns([2, 1])
            
            with col1:
                # OCR模式选择
                ocr_mode = st.selectbox(
                    "选择OCR模式", 
                    ["local", "remote", "api"],
                    index=0,  # 默认选择local
                    help="local: 本地GPU模式，remote: 远程服务器，api: 云端API",
                    key="ocr_mode_selector"
                )
                
                # 显示模式说明
                mode_descriptions = {
                    "local": "使用本地GPU进行OCR识别（速度快，需要GPU）",
                    "remote": "使用远程服务器进行OCR识别（稳定性好）",
                    "api": "使用云端API进行OCR识别（无需本地资源）"
                }
                st.caption(f"💡 {mode_descriptions[ocr_mode]}")
            
            with col2:
                st.markdown("&nbsp;")  # 空行对齐
                st.markdown("#### 🚀 处理模式")
                processing_mode = st.radio(
                    "选择处理模式",
                    ["串行处理", "并发处理"],
                    index=1,  # 默认选择并发
                    horizontal=True,
                    help="并发处理速度更快，但消耗更多系统资源"
                )

                # 并发参数设置
                if processing_mode == "并发处理":
                    col1, col2 = st.columns(2)
                    with col1:
                        max_workers = st.slider("并发线程数", 1, 16, 8)
                    with col2:
                        batch_size = st.slider("批次大小", 10, 100, 50)

                # 修改启动按钮
                if st.button("🚀 启动批量识别", key="start_batch_ocr"):
                    if processing_mode == "串行处理":
                        DashboardUIComponents._start_serial_recognition(selected_exam_id, students, questions, ocr_mode)
                    else:
                        DashboardUIComponents._start_concurrent_recognition(selected_exam_id, students, questions, ocr_mode)
                # 停止按钮
                if st.button(
                    "⏹️ 停止任务", 
                    key="stop_batch_task", 
                    use_container_width=True,
                    type="secondary"
                ):
                    try:
                        # 调用后端API停止OCR服务
                        result = api_client.stop_ocr_service()
                        st.success(f"✅ {result.get('message', 'OCR服务停止请求已发送')}")
                        logger.info("已通过API请求停止OCR服务")
                    except Exception as e:
                        logger.error(f"调用停止API失败: {e}")
                        st.error(f"⚠️ 停止请求失败: {e}")
            
            # 批量评分配置和按钮
            st.markdown("---")
            st.markdown("### 📝 批量评分配置")
            col1, col2 = st.columns([2, 1])
            with col1:
                # 评分模式选择
                grade_mode = st.selectbox(
                    "选择评分模式", 
                    ["api", "remote", "local"],
                    index=0,  # 默认选择api
                    help="api: 云端API, remote: 远程服务器, local: 本地GPU",
                    key="grade_mode_selector"
                )
                st.caption(f"💡 当前评分模式: {grade_mode}")
            with col2:
                st.markdown("&nbsp;")
                if st.button("🚀 启动批量评分", key="start_batch_grade"):
                    try:
                        current_user_id = auth_manager.get_current_user_id()
                        logger.info(f"用户{current_user_id}启动批量评分 exam_id={selected_exam_id}, mode={grade_mode}")
                        st.info("正在批量评分，请稍候...")
                        result = api_client.batch_grade(
                            exam_id=selected_exam_id,
                            mode=grade_mode,
                            user_id=current_user_id
                        )
                        logger.info(f"批量评分完成 exam_id={selected_exam_id}, 成功{result.get('success_count', 0)}，失败{result.get('failed_count', 0)}")
                        st.success(f"批量评分完成！共处理 {result.get('total_processed', 0)} 条，成功 {result.get('success_count', 0)}，失败 {result.get('failed_count', 0)}")
                        errors = result.get('errors', [])
                        if errors:
                            with st.expander(f"查看详细错误 ({len(errors)})"):
                                for err in errors:
                                    st.error(err)
                    except Exception as e:
                        logger.info(f"批量评分异常: {e}")
                        st.error(f"批量评分失败: {e}")
                        import traceback
                        st.code(traceback.format_exc())
                # 新增终止按钮
                if st.button("🛑 终止识别服务", key="abort_batch_grade"):
                    try:
                        current_user_id = auth_manager.get_current_user_id()
                        logger.info(f"用户{current_user_id}请求终止批量评分 exam_id={selected_exam_id}")
                        api_client.abort_batch_grade(exam_id=selected_exam_id, user_id=current_user_id)
                        st.warning("已请求终止识别服务，稍候生效。")
                    except Exception as e:
                        logger.info(f"终止批量评分异常: {e}")
                        st.error(f"终止请求失败: {e}")
            
            # 使用说明
            st.markdown("---")
            st.markdown("### 💡 使用说明")
            with st.expander("点击查看详细说明"):
                st.markdown("""
                **批量识别说明**：
                1. 选择要处理的试卷
                2. 选择合适的OCR模式
                3. 点击"启动批量识别"按钮
                4. 系统将串行处理所有学生的所有题目
                5. 查看前端界面的实时进度信息
                
                **注意事项**：
                - 串行识别会逐个处理每道题目
                - 前端界面会显示实时进度
                - 如需停止任务，请点击"停止任务"按钮
                - 建议在网络稳定的环境下进行
                """)
            
            # 诊断工具
            st.markdown("---")
            st.markdown("### 🔧 诊断工具")
            with st.expander("图片诊断 - 检查可能的问题图片"):
                # 获取考试的题目ID列表
                questions_list = exam_paper.get('questions', []) if isinstance(exam_paper, dict) else exam_paper.questions
                question_ids = [q.get('id') if isinstance(q, dict) else q.id for q in questions_list]
                
                col1, col2 = st.columns(2)
                with col1:
                    diag_student_id = st.number_input("学生ID", min_value=1, key="diag_student")
                with col2:
                    # 使用下拉框选择题目ID
                    if question_ids:
                        diag_question_id = st.selectbox("题目ID", options=question_ids, key="diag_question")
                    else:
                        st.warning("该试卷暂无题目数据")
                        diag_question_id = None
                
                if diag_question_id is not None and st.button("🔍 诊断图片", key="diagnose_image"):
                    DashboardUIComponents._diagnose_image(selected_exam_id, diag_student_id, diag_question_id)
                    
        except Exception as e:
            st.error(f"加载操作面板失败: {e}")
            with st.expander("🔍 详细错误信息"):
                st.code(str(e))

    @staticmethod
    def _start_serial_recognition(exam_id: str, students: List[Dict], questions: List[Dict], ocr_mode: str):
        """启动串行识别任务 - 基于get_unrecognized_images的新版本"""
        import pathlib
        import time
        
        # ❗ 在任务开始前获取用户ID
        try:
            current_user_id = auth_manager.get_current_user_id()
        except Exception as e:
            st.error(f"无法获取当前用户信息，任务中止: {e}")
            logger.error(f"串行识别前获取用户ID失败: {e}", exc_info=True)
            return

        # 在任务开始时重置停止请求标志
        st.session_state.stop_requested = False

        st.info(f"🚀 开始串行识别任务 (模式: {ocr_mode})")
        
        # 1. 使用新的get_unrecognized_images API获取待处理任务
        st.info("🔍 正在获取未识别的图片列表...")
        check_start_time = time.time()
        
        try:
            unrecognized_images = api_client.list_unrecognized_images(exam_id)
            check_time = time.time() - check_start_time
            
            total_tasks = len(unrecognized_images)
            st.success(f"✅ 获取未识别图片完成！耗时: {check_time:.1f}秒")
            st.success(f"📊 待处理任务数: {total_tasks}")
            
            if total_tasks == 0:
                st.success("🎉 所有任务已完成，无需处理！")
                return
                
        except Exception as e:
            st.error(f"获取未识别图片失败: {e}")
            logger.error(f"获取未识别图片失败: {e}", exc_info=True)
            return
        
        # 创建进度条和状态显示
        progress_bar = st.progress(0)
        status_text = st.empty()
        error_text = st.empty()
        
        # 为停止按钮创建一个占位符
        stop_button_placeholder = st.empty()
        
        # 统计信息
        start_time = time.time()
        completed_tasks = 0
        success_count = 0
        failed_count = 0
        failed_tasks = []  # 记录失败的任务详情
        timeout_tasks = []  # 记录超时的任务详情
        
        # 创建超时任务文件路径
        import json
        from pathlib import Path
        timeout_file = Path(f"log/timeout_tasks_{exam_id}_{int(time.time())}.json")
        
        def save_timeout_task(timeout_info):
            """立即保存超时任务信息到文件"""
            try:
                # 读取现有数据（如果文件存在）
                existing_data = {"tasks": [], "exam_id": exam_id, "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")}
                if timeout_file.exists():
                    try:
                        with open(timeout_file, 'r', encoding='utf-8') as f:
                            existing_data = json.load(f)
                    except:
                        pass  # 如果读取失败，使用默认数据
                
                # 添加新的超时任务
                existing_data["tasks"].append(timeout_info)
                existing_data["total_timeout_tasks"] = len(existing_data["tasks"])
                existing_data["last_update"] = time.strftime("%Y-%m-%d %H:%M:%S")
                
                # 保存到文件
                with open(timeout_file, 'w', encoding='utf-8') as f:
                    json.dump(existing_data, f, ensure_ascii=False, indent=2)
                
                logger.info(f"超时任务已保存到: {timeout_file}")
                
            except Exception as e:
                logger.error(f"保存超时任务文件失败: {e}")
        
        # 配置参数
        TASK_TIMEOUT = 350  # 单个任务超时时间（秒）- 底层OCR 300秒 + 50秒开销
        MAX_RETRIES = 1    # 最大重试次数
        
        def run_with_timeout(func, timeout_seconds):
            """使用ThreadPoolExecutor实现超时控制"""
            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(func)
                try:
                    return future.result(timeout=timeout_seconds)
                except FutureTimeoutError:
                    raise TimeoutError(f"任务超时 ({timeout_seconds}秒)")
        
        # 逐个处理每个未识别的图片
        for task_idx, img_info in enumerate(unrecognized_images):
            # 在循环的每次迭代中都绘制停止按钮
            if stop_button_placeholder.button("⏹️ 停止任务", key=f"stop_serial_{task_idx}"):
                st.session_state.stop_requested = True
                st.warning("停止请求已收到，将在当前任务完成后终止...")

            # 检查是否收到了停止请求
            if st.session_state.get('stop_requested', False):
                status_text.warning("任务已被用户手动停止。")
                break # 中断最外层循环
            
            student_id = img_info['student_id']
            question_id = img_info['question_id']
            full_path = img_info['full_path']
            question_type = img_info['question_type']
            current_task = completed_tasks + 1
            
            # 更新状态信息
            status_text.text(f"🔄 正在处理学生 {student_id} 的题目 {question_id} ({current_task}/{total_tasks})")
            
            retry_count = 0
            task_success = False
            
            while retry_count <= MAX_RETRIES and not task_success:
                try:
                    # 检查图片文件
                    img_path = pathlib.Path(full_path)
                    if not img_path.exists():
                        logger.warning(f"图片文件不存在: {full_path}")
                        failed_tasks.append(f"学生{student_id}-题目{question_id}: 图片文件不存在")
                        failed_count += 1
                        break
                    
                    # 检查图片大小
                    file_size = img_path.stat().st_size / (1024 * 1024)  # MB
                    if file_size > 10:  # 大于10MB的图片
                        logger.warning(f"图片文件过大: {file_size:.2f}MB - {full_path}")
                        status_text.text(f"⚠️ 检测到大图片 ({file_size:.2f}MB)，正在处理...")
                    
                    # 读取图片数据
                    with open(img_path, 'rb') as f:
                        img_bytes = f.read()
                    
                    # 使用超时机制进行OCR识别
                    def execute_ocr_task():
                        return api_client.ocr(
                            img_bytes,
                            mode=ocr_mode,
                            question_type=question_type
                        )
                    
                    recognized_text = run_with_timeout(execute_ocr_task, TASK_TIMEOUT)
                    
                    # 识别成功后，立即将结果写入数据库
                    try:
                        api_client.upsert_ocr_result(
                            exam_id=exam_id,
                            student_id=student_id,
                            question_id=question_id,
                            text=recognized_text,
                            user_id=current_user_id,
                        )
                    except Exception as db_exc:
                        logger.error(f"串行识别后写入数据库失败: {db_exc}", exc_info=True)
                        # 即使写入失败，也认为OCR任务成功，避免重试。记录错误即可。
                        failed_tasks.append(f"学生{student_id}-题目{question_id}: DB写入失败")

                    logger.info(f"✅ 识别成功: 学生 {student_id}, 题目 {question_id}, 结果: {recognized_text[:50]}...")
                    success_count += 1
                    task_success = True
                    
                except TimeoutError as e:
                    retry_count += 1
                    if retry_count > MAX_RETRIES:
                        logger.error(f"⏰ 任务超时，已达到最大重试次数: 学生 {student_id}, 题目 {question_id}")
                        failed_tasks.append(f"学生{student_id}-题目{question_id}: 超时(已重试{MAX_RETRIES}次)")
                        failed_count += 1
                        
                        # 记录超时任务的详细信息
                        timeout_info = {
                            "exam_id": exam_id,
                            "student_id": student_id,
                            "question_id": question_id,
                            "question_type": question_type,
                            "full_path": full_path,
                            "img_path": str(img_path) if 'img_path' in locals() else None,
                            "file_size_mb": file_size if 'file_size' in locals() else None,
                            "timeout_seconds": TASK_TIMEOUT,
                            "retry_count": retry_count,
                            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                            "error_type": "timeout"
                        }
                        timeout_tasks.append(timeout_info)
                        
                        # 🔥 立即保存超时任务到文件
                        save_timeout_task(timeout_info)
                        st.warning(f"⏰ 任务超时已保存: 学生{student_id}-题目{question_id}")
                        
                    else:
                        logger.warning(f"⏰ 任务超时，正在重试 ({retry_count}/{MAX_RETRIES}): 学生 {student_id}, 题目 {question_id}")
                        status_text.text(f"⏰ 任务超时，重试中 ({retry_count}/{MAX_RETRIES})...")
                        time.sleep(2)  # 等待2秒后重试
                        
                except Exception as e:
                    retry_count += 1
                    if retry_count > MAX_RETRIES:
                        logger.error(f"❌ 识别失败，已达到最大重试次数: 学生 {student_id}, 题目 {question_id}, 错误: {e}")
                        failed_tasks.append(f"学生{student_id}-题目{question_id}: {str(e)[:50]}...")
                        failed_count += 1
                    else:
                        logger.warning(f"❌ 识别失败，正在重试 ({retry_count}/{MAX_RETRIES}): 学生 {student_id}, 题目 {question_id}, 错误: {e}")
                        status_text.text(f"❌ 任务失败，重试中 ({retry_count}/{MAX_RETRIES})...")
                        time.sleep(1)  # 等待1秒后重试
            
            # 更新进度
            completed_tasks += 1
            progress = completed_tasks / total_tasks
            progress_bar.progress(progress)
            
            # 每处理10个任务，显示一次详细进度
            if completed_tasks % 10 == 0:
                elapsed = time.time() - start_time
                avg_time = elapsed / completed_tasks
                remaining_tasks = total_tasks - completed_tasks
                estimated_remaining = avg_time * remaining_tasks
                
                status_text.text(f"📈 已完成 {completed_tasks}/{total_tasks} "
                               f"(成功:{success_count}, 失败:{failed_count}) "
                               f"预计剩余: {estimated_remaining/60:.1f}分钟")
            
            # 简短延迟，避免过快请求
            time.sleep(0.1)
        
        # 计算耗时
        elapsed_time = time.time() - start_time
        
        # 显示完成信息
        status_text.text(f"✅ 识别完成！")
        st.success(f"🎉 串行识别任务完成")
        
        # 详细统计信息
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("总任务数", total_tasks)
        with col2:
            st.metric("成功识别", success_count, delta=f"{success_count/total_tasks*100:.1f}%")
        with col3:
            st.metric("失败任务", failed_count, delta=f"{failed_count/total_tasks*100:.1f}%")
        with col4:
            st.metric("总耗时", f"{elapsed_time/60:.1f}分钟")
        
        # 显示失败任务详情
        if failed_count > 0:
            with st.expander(f"⚠️ 查看失败任务详情 ({failed_count}个)"):
                for task_info in failed_tasks[:20]:  # 最多显示20个
                    st.text(task_info)
                if len(failed_tasks) > 20:
                    st.text(f"... 还有 {len(failed_tasks) - 20} 个失败任务")
        
        # 显示超时任务统计
        if timeout_tasks:
            st.warning(f"⏰ 本次处理中共发现 {len(timeout_tasks)} 个超时任务")
            st.info(f"💡 超时任务详细信息已实时保存到: {timeout_file}")
            st.info(f"📋 您可以查看该文件来了解超时任务的具体信息，便于人工调试")
        
        # 性能统计
        st.info(f"📊 平均处理时间: {elapsed_time/total_tasks:.2f}秒/任务")
        if success_count > 0:
            st.info(f"🎯 成功率: {success_count/total_tasks*100:.1f}%")

        # 清理停止按钮
        stop_button_placeholder.empty()

    @staticmethod
    def _start_concurrent_recognition(exam_id: str, students: List[Dict], questions: List[Dict], ocr_mode: str):
        """启动并发识别任务 - 高性能版本（优化检查逻辑）"""
        import threading
        import queue
        from concurrent.futures import ThreadPoolExecutor, as_completed
        
        st.info(f"🚀 启动并发识别任务 (模式: {ocr_mode})")
        
        # 1. 获取待处理任务（与串行识别一致，直接查后端）
        st.info("🔍 正在获取未识别的图片列表...")
        check_start_time = time.time()
        try:
            pending_tasks = api_client.list_unrecognized_images(exam_id)
            check_time = time.time() - check_start_time
            total_tasks = len(pending_tasks)
            original_total = total_tasks  # 直接用未识别图片数
            skipped_tasks = 0
            st.success(f"✅ 获取未识别图片完成！耗时: {check_time:.1f}秒")
            st.success(f"📊 待处理任务数: {total_tasks}")
            if total_tasks == 0:
                st.success("🎉 所有任务已完成，无需处理！")
                return
        except Exception as e:
            st.error(f"获取未识别图片失败: {e}")
            logger.error(f"获取未识别图片失败: {e}", exc_info=True)
            return

        # ❗ 获取当前用户ID，并传递给工作线程
        try:
            current_user_id = auth_manager.get_current_user_id()
        except Exception as e:
            st.error(f"无法获取当前用户信息，任务中止: {e}")
            logger.error(f"并发识别前获取用户ID失败: {e}", exc_info=True)
            return

        # 为停止按钮创建一个占位符
        stop_button_placeholder = st.empty()
        # 在任务开始时重置停止请求标志
        st.session_state.stop_requested = False

        # 2. 创建并发处理函数
        def process_single_task(task, user_id_for_task):
            """处理单个OCR任务（直接用unrecognized_images返回的字段）"""
            try:
                student_id = task['student_id']
                question_id = task['question_id']
                full_path = task['full_path']
                question_type = task.get('question_type', 'unknown')
                from pathlib import Path
                img_path = Path(full_path)
                if not img_path.exists():
                    return {
                        'success': False,
                        'student_id': student_id,
                        'question_id': question_id,
                        'error': '图片文件不存在'
                    }
                with open(img_path, 'rb') as f:
                    img_bytes = f.read()
                result = api_client.ocr(
                    img_bytes,
                    mode=ocr_mode,
                    question_type=question_type 
                )
                try:
                    api_client.upsert_ocr_result(
                        exam_id=exam_id,
                        student_id=student_id,
                        question_id=question_id,
                        text=result,
                        user_id=user_id_for_task,
                    )
                    logger.info(f"写入数据库成功:试卷 {exam_id}, 学生 {student_id}, 题目 {question_id}")
                except Exception as db_exc:
                    return {
                        'success': False,
                        'student_id': student_id,
                        'question_id': question_id,
                        'error': f"DB写入失败: {db_exc}"
                    }
                return {
                    'success': True,
                    'student_id': student_id,
                    'question_id': question_id,
                    'result': result
                }
            except Exception as e:
                return {
                    'success': False,
                    'student_id': task.get('student_id'),
                    'question_id': task.get('question_id'),
                    'error': str(e)
                }

        # 3. 设置并发参数
        MAX_WORKERS = 16  # 并发线程数，可根据系统性能调整
        BATCH_SIZE = 10  # 批次大小
        
        # 4. 创建进度显示
        progress_bar = st.progress(0)
        status_text = st.empty()
        stats_placeholder = st.empty()
        failed_stream_container = st.container()  # 新增：用于流式展示失败任务
        
        # 5. 统计信息
        start_time = time.time()
        completed_tasks = 0
        success_count = 0
        failed_count = 0
        failed_tasks = []
        timeout_tasks = []  # 记录超时的任务详情
        
        # 6. 分批并发处理
        for batch_start in range(0, total_tasks, BATCH_SIZE):
            # 在每批任务开始前，绘制停止按钮并检查状态
            if stop_button_placeholder.button("⏹️ 停止并发任务", key=f"stop_concurrent_{batch_start}"):
                st.session_state.stop_requested = True
                st.warning("停止请求已收到，将在当前批次处理完毕后终止...")

            if st.session_state.get('stop_requested', False):
                status_text.warning("任务已被用户手动停止。")
                break

            batch_end = min(batch_start + BATCH_SIZE, total_tasks)
            batch_tasks = pending_tasks[batch_start:batch_end]
            batch_num = batch_start // BATCH_SIZE + 1
            total_batches = (total_tasks + BATCH_SIZE - 1) // BATCH_SIZE
            
            status_text.text(f"🔄 处理批次 {batch_num}/{total_batches} (任务 {batch_start+1}-{batch_end})")
            
            # 使用ThreadPoolExecutor并发处理当前批次
            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                # 提交所有任务
                futures = {executor.submit(process_single_task, task, current_user_id): task for task in batch_tasks}
                
                # 处理完成的任务
                for future in as_completed(futures):
                    result = future.result()
                    completed_tasks += 1
                    
                    if result['success']:
                        success_count += 1
                    else:
                        failed_count += 1
                        failed_tasks.append(
                            f"学生{result['student_id']}-题目{result['question_id']}: {result['error']}"
                        )
                        # 新增：流式展示最近20条失败
                        with failed_stream_container:
                            if len(failed_tasks) <= 20:
                                st.error(failed_tasks[-1])
                            elif len(failed_tasks) == 21:
                                st.info(f"... 仅展示最近20条，更多请见最终统计 ...")
                    
                    # 更新进度
                    progress = completed_tasks / total_tasks
                    progress_bar.progress(progress)
                    
                    # 更新统计信息
                    elapsed = time.time() - start_time
                    if elapsed > 0:
                        speed = completed_tasks / elapsed * 60  # 任务/分钟
                        remaining_tasks = total_tasks - completed_tasks
                        eta = remaining_tasks / (completed_tasks / elapsed) if completed_tasks > 0 else 0
                        
                        stats_placeholder.text(
                            f"📊 进度: {completed_tasks}/{total_tasks} ({progress:.1%}) | "
                            f"成功: {success_count} | 失败: {failed_count} | "
                            f"速度: {speed:.1f}任务/分钟 | 预计剩余: {eta/60:.1f}分钟"
                        )
            
            # 批次间短暂休息，避免过载
            time.sleep(0.5)
        
        # 7. 显示最终结果
        stop_button_placeholder.empty() # 清理按钮
        elapsed_time = time.time() - start_time
        final_speed = completed_tasks / elapsed_time * 60 if elapsed_time > 0 else 0
        
        status_text.text("✅ 并发识别完成！")
        st.success(f"🎉 并发识别任务完成！")
        
        # 详细统计
        col1, col2, col3, col4, col5 = st.columns(5)
        with col1:
            st.metric("总任务数", total_tasks)
        with col2:
            st.metric("成功完成", success_count, delta=f"{success_count/total_tasks*100:.1f}%")
        with col3:
            st.metric("失败任务", failed_count, delta=f"{failed_count/total_tasks*100:.1f}%")
        with col4:
            st.metric("平均速度", f"{final_speed:.1f}任务/分钟")
        with col5:
            st.metric("总耗时", f"{elapsed_time/60:.1f}分钟")
        
        # 显示失败详情
        if failed_tasks:
            st.markdown("### ❌ 失败任务详情")
            for task in failed_tasks[:20]:  # 只显示前20个
                st.error(task)
            if len(failed_tasks) > 20:
                st.info(f"... 还有 {len(failed_tasks) - 20} 个失败任务")
        
        # 性能对比和预估
        if final_speed > 0:
            improvement = final_speed / 22.18  # 与原来的串行速度对比
            st.info(f"🚀 性能提升: {improvement:.1f}x (从 22.18 提升到 {final_speed:.1f} 任务/分钟)")
            
            # 预估完成全部任务的时间
            if skipped_tasks > 0:
                st.info(f"💡 智能跳过: 本次跳过了 {skipped_tasks} 个已完成任务，节省了 {skipped_tasks/final_speed:.1f} 分钟")
            
            # 预估全部任务时间（考虑已完成的）
            remaining_in_exam = original_total - skipped_tasks - success_count
            if remaining_in_exam > 0:
                estimated_remaining_time = remaining_in_exam / final_speed / 60  # 小时
                st.info(f"🕒 按此速度完成剩余 {remaining_in_exam} 个任务预计需要: {estimated_remaining_time:.1f} 小时")
            
            # 完成全部156108任务的预估
            estimated_total_time = 156108 / final_speed / 60  # 小时
            st.info(f"🌟 按此速度完成全部 156108 任务预计需要: {estimated_total_time:.1f} 小时")

    @staticmethod
    def show_grading_status():
        """显示阅卷情况统计"""
        try:
            # 获取试卷列表
            exams = api_client.list_exams()
            
            if not exams:
                st.warning("暂无可用试卷")
                return
            
            # 试卷选择
            exam_options = {f"{exam.get('name', exam.get('exam_id', 'unknown'))}": exam.get("exam_id", "unknown") for exam in exams}
            selected_exam_name = st.selectbox("选择试卷", list(exam_options.keys()), key="grading_status_exam_selector")
            selected_exam_id = exam_options[selected_exam_name]
            
            # 获取阅卷情况统计
            grading_stats = api_client.get_grading_status(selected_exam_id)
            
            if not grading_stats:
                st.warning("该试卷暂无阅卷数据")
                return
            
            # 显示基础统计信息
            st.markdown("### 📊 基础统计")
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                st.metric("学生总数", grading_stats.get("student_count", 0))
            with col2:
                st.metric("已评分学生", grading_stats.get("graded_student_count", 0))
            with col3:
                completion_rate = grading_stats.get("grading_completion_rate", 0)
                st.metric("评分完成率", f"{completion_rate}%")
            with col4:
                total_score = grading_stats.get("total_score", 0)
                st.metric("试卷总分", total_score)
            
            # 分数统计
            st.markdown("### 📈 分数统计")
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                avg_score = grading_stats.get("avg_score", 0)
                st.metric("平均分", f"{avg_score:.1f}")
            with col2:
                max_score = grading_stats.get("max_score", 0)
                st.metric("最高分", f"{max_score:.1f}")
            with col3:
                min_score = grading_stats.get("min_score", 0)
                st.metric("最低分", f"{min_score:.1f}")
            with col4:
                pass_rate = grading_stats.get("pass_rate", 0)
                st.metric("及格率", f"{pass_rate}%")
            
            # 分数分布图表
            st.markdown("### 📊 分数分布")
            score_distribution = grading_stats.get("score_distribution", [])
            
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
                    title=f"{grading_stats.get('exam_name', '试卷')} - 分数分布（饼图）",
                    hover_data=['百分比'],
                    color_discrete_sequence=px.colors.qualitative.Set2
                )
                fig_pie.update_traces(textposition='inside', textinfo='percent+label')
                st.plotly_chart(fig_pie, use_container_width=True)
                # 直方图（分数区间颜色区分，顶部数字完整显示）
                fig_bar = px.bar(
                    df,
                    x='分数区间',
                    y='人数',
                    text='人数',
                    title=f"{grading_stats.get('exam_name', '试卷')} - 分数分布（直方图）",
                    labels={'分数区间': '分数区间', '人数': '人数'},
                    color='分数区间',
                    color_discrete_sequence=px.colors.qualitative.Set2
                )
                fig_bar.update_traces(textposition='outside', textfont_size=14)
                max_y = df['人数'].max()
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

            st.markdown("### 📝 题目平均分")
            question_difficulty = grading_stats.get("question_difficulty", [])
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

            # 及格率
            st.markdown("### 🎯 及格率统计")
            pass_count = grading_stats.get("pass_count", 0)
            pass_rate = grading_stats.get("pass_rate", 0)
            pass_threshold = grading_stats.get("pass_threshold", 0)
            st.markdown(f"**及格线** (≥{pass_threshold:.1f}分，得分率20%)")
            st.progress(pass_rate / 100)
            st.caption(f"及格人数: {pass_count} / {grading_stats.get('student_count', 0)} ({pass_rate}%)")
            # 学生排名
            st.markdown("### 🏆 学生排名（前20名）")
            top_students = grading_stats.get("top_students", [])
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
            # 按钮key和session_state分离
            if st.button("查看该区间学生明细", key="show_score_range_detail_btn"):
                st.session_state['show_score_range_detail_flag'] = True
                st.session_state['score_range_detail_selected'] = selected_range
                st.session_state['score_range_detail_page'] = 1
            # 明细展示区（在题目难度分析后新开一部分）
            if st.session_state.get('show_score_range_detail_flag', False):
                st.markdown("---")
                st.markdown(f"#### 分数区间 {st.session_state['score_range_detail_selected']} 学生明细")
                min_score, max_score = [float(x) for x in st.session_state['score_range_detail_selected'].split('-')]
                page = st.session_state.get('score_range_detail_page', 1)
                page_size = 20
                offset = (page - 1) * page_size
                result = api_client.get_students_by_score_range(selected_exam_id, min_score, max_score, offset, page_size)
                total = result.get('total', 0)
                students = result.get('students', [])
                import math
                total_pages = max(1, math.ceil(total / page_size))
                st.markdown(f"共 {total} 人，当前第 {page}/{total_pages} 页")
                st.dataframe(students, use_container_width=True)
                col_prev, col_next, col_close = st.columns([1,1,2])
                with col_prev:
                    if page > 1 and st.button("上一页", key="score_range_prev_btn"):
                        st.session_state['score_range_detail_page'] = page - 1
                        st.rerun()
                with col_next:
                    if page < total_pages and st.button("下一页", key="score_range_next_btn"):
                        st.session_state['score_range_detail_page'] = page + 1
                        st.rerun()
                with col_close:
                    if st.button("关闭明细", key="score_range_close_btn"):
                        st.session_state['show_score_range_detail_flag'] = False
                        st.session_state['score_range_detail_selected'] = None
                        st.session_state['score_range_detail_page'] = 1
                        st.rerun()

        except Exception as e:
            st.error(f"获取阅卷情况失败: {e}")
            logger.error(f"获取阅卷情况失败: {e}", exc_info=True)

    @staticmethod
    def _diagnose_image(exam_id: str, student_id: int, question_id: str):
        """诊断单张图片的OCR结果"""
        try:
            # 获取图片路径
            img_path = api_client.get_image_path(exam_id, student_id, question_id)
            if not img_path:
                st.error(f"未找到图片: 试卷ID={exam_id}, 学生ID={student_id}, 题目ID={question_id}")
                return

            # 读取图片
            with open(img_path, 'rb') as f:
                img_bytes = f.read()

            # 显示图片
            st.image(img_bytes, caption=f"试卷ID: {exam_id}, 学生ID: {student_id}, 题目ID: {question_id}", use_column_width=True)

            # 获取OCR结果
            ocr_result = api_client.get_ocr_result(exam_id, student_id, question_id)
            if ocr_result:
                st.markdown("### OCR结果")
                st.text(ocr_result.get('text', '暂无识别结果'))
                st.caption(f"识别时间: {ocr_result.get('timestamp', 'N/A')}")
                st.caption(f"用户: {ocr_result.get('user_id', 'N/A')}")
            else:
                st.warning(f"未找到OCR结果: 试卷ID={exam_id}, 学生ID={student_id}, 题目ID={question_id}")

        except Exception as e:
            st.error(f"诊断图片失败: {e}")
            logger.error(f"诊断图片失败: {e}", exc_info=True)




