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
            
            st.markdown("---")
            
            # OCR识别配置和按钮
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
        """启动串行识别任务 - 改进版，增加超时和错误恢复"""
        import pathlib
        import signal
        import time
        from contextlib import contextmanager
        
        st.info(f"🚀 开始串行识别任务 (模式: {ocr_mode})")
        st.info(f"📊 总共需要处理 {len(students)} 名学生的 {len(questions)} 道题目")
        
        # 计算总任务数
        total_tasks = len(students) * len(questions)
        
        # 创建进度条和状态显示
        progress_bar = st.progress(0)
        status_text = st.empty()
        error_text = st.empty()
        
        # 统计信息
        start_time = time.time()
        completed_tasks = 0
        success_count = 0
        failed_count = 0
        skipped_count = 0
        failed_tasks = []  # 记录失败的任务详情
        
        # 配置参数
        TASK_TIMEOUT = 60  # 单个任务超时时间（秒）
        MAX_RETRIES = 2    # 最大重试次数
        
        def run_with_timeout(func, timeout_seconds):
            """使用ThreadPoolExecutor实现超时控制"""
            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(func)
                try:
                    return future.result(timeout=timeout_seconds)
                except FutureTimeoutError:
                    raise TimeoutError(f"任务超时 ({timeout_seconds}秒)")
        
        # 逐个处理每个学生的每道题
        for student_idx, student in enumerate(students):
            student_id = student.get('id') or student.get('student_id')
            
            for question_idx, question in enumerate(questions):
                question_id = question.get('id') or question.get('question_id')
                current_task = completed_tasks + 1
                
                # 更新状态信息
                status_text.text(f"🔄 正在处理学生 {student_id} 的题目 {question_id} ({current_task}/{total_tasks})")
                
                retry_count = 0
                task_success = False
                
                while retry_count <= MAX_RETRIES and not task_success:
                    try:
                        # 获取图片路径
                        image_path = api_client.assign_image(exam_id, student_id, question_id)
                        
                        if not image_path:
                            logger.warning(f"无法获取图片路径: 学生 {student_id}, 题目 {question_id}")
                            failed_tasks.append(f"学生{student_id}-题目{question_id}: 图片路径获取失败")
                            failed_count += 1
                            break
                        
                        # 检查图片文件
                        img_path = pathlib.Path(image_path)
                        if not img_path.exists():
                            logger.warning(f"图片文件不存在: {image_path}")
                            failed_tasks.append(f"学生{student_id}-题目{question_id}: 图片文件不存在")
                            failed_count += 1
                            break
                        
                        # 检查图片大小
                        file_size = img_path.stat().st_size / (1024 * 1024)  # MB
                        if file_size > 10:  # 大于10MB的图片
                            logger.warning(f"图片文件过大: {file_size:.2f}MB - {image_path}")
                            status_text.text(f"⚠️ 检测到大图片 ({file_size:.2f}MB)，正在处理...")
                        
                        # 读取图片数据
                        with open(img_path, 'rb') as f:
                            img_bytes = f.read()
                        
                        # 使用超时机制进行OCR识别
                        def execute_ocr_task():
                            return api_client.ocr(
                                img_bytes,
                                exam_id=exam_id,
                                student_id=student_id,
                                question_id=question_id,
                                mode=ocr_mode,
                                question_type=question.get('type', 'unknown')
                            )
                        
                        recognized_text = run_with_timeout(execute_ocr_task, TASK_TIMEOUT)
                        
                        logger.info(f"✅ 识别成功: 学生 {student_id}, 题目 {question_id}, 结果: {recognized_text[:50]}...")
                        success_count += 1
                        task_success = True
                        
                    except TimeoutError as e:
                        retry_count += 1
                        if retry_count > MAX_RETRIES:
                            logger.error(f"⏰ 任务超时，已达到最大重试次数: 学生 {student_id}, 题目 {question_id}")
                            failed_tasks.append(f"学生{student_id}-题目{question_id}: 超时(已重试{MAX_RETRIES}次)")
                            failed_count += 1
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
        
        # 性能统计
        st.info(f"📊 平均处理时间: {elapsed_time/total_tasks:.2f}秒/任务")
        if success_count > 0:
            st.info(f"🎯 成功率: {success_count/total_tasks*100:.1f}%")

    @staticmethod
    def _diagnose_image(exam_id: str, student_id: int, question_id: int):
        """诊断特定图片的信息和潜在问题"""
        import pathlib
        from PIL import Image
        
        try:
            # 获取图片路径
            image_path = api_client.assign_image(exam_id, student_id, question_id)
            
            if not image_path:
                st.error(f"❌ 无法获取图片路径: 学生 {student_id}, 题目 {question_id}")
                return
            
            img_path = pathlib.Path(image_path)
            if not img_path.exists():
                st.error(f"❌ 图片文件不存在: {image_path}")
                return
            
            # 获取文件信息
            file_size = img_path.stat().st_size
            file_size_mb = file_size / (1024 * 1024)
            
            # 读取图片并获取尺寸
            try:
                with Image.open(img_path) as img:
                    width, height = img.size
                    mode = img.mode
                    total_pixels = width * height
            except Exception as e:
                st.error(f"❌ 无法读取图片: {e}")
                return
            
            # 显示诊断结果
            st.success(f"✅ 图片诊断完成")
            
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("文件大小", f"{file_size_mb:.2f} MB")
                st.metric("图片宽度", f"{width} px")
            with col2:
                st.metric("图片高度", f"{height} px") 
                st.metric("像素总数", f"{total_pixels:,}")
            with col3:
                st.metric("颜色模式", mode)
                
                # 预测处理时间
                base_time = 10  # 基础处理时间（秒）
                size_factor = file_size_mb / 2  # 每2MB增加时间
                pixel_factor = total_pixels / (1920 * 1080)  # 相对于1080p的倍数
                estimated_time = base_time + (size_factor * 5) + (pixel_factor * 3)
                st.metric("预计处理时间", f"{estimated_time:.1f} 秒")
            
            # 风险评估
            risks = []
            if file_size_mb > 10:
                risks.append("🔴 文件过大 (>10MB)")
            elif file_size_mb > 5:
                risks.append("🟡 文件较大 (>5MB)")
            
            if total_pixels > 10000000:  # 1000万像素
                risks.append("🔴 像素数过多 (>1000万)")
            elif total_pixels > 5000000:   # 500万像素
                risks.append("🟡 像素数较多 (>500万)")
            
            if estimated_time > 60:
                risks.append("🔴 预计处理时间过长 (>60秒)")
            elif estimated_time > 30:
                risks.append("🟡 预计处理时间较长 (>30秒)")
            
            if risks:
                st.warning("⚠️ 潜在风险:")
                for risk in risks:
                    st.text(f"  • {risk}")
            else:
                st.success("✅ 图片看起来正常，应该能够正常处理")
            
            # 显示图片路径
            st.info(f"📁 图片路径: {image_path}")
            
        except Exception as e:
            st.error(f"❌ 诊断失败: {e}")
            logger.error(f"图片诊断失败: {e}", exc_info=True)

    @staticmethod
    def _start_concurrent_recognition(exam_id: str, students: List[Dict], questions: List[Dict], ocr_mode: str):
        """启动并发识别任务 - 高性能版本（优化检查逻辑）"""
        import threading
        import queue
        from concurrent.futures import ThreadPoolExecutor, as_completed
        
        st.info(f"🚀 启动并发识别任务 (模式: {ocr_mode})")
        
        # 1. 优化：使用批量API检查已完成的任务
        st.info("🔍 正在批量检查已完成的任务...")
        pending_tasks = []
        check_start_time = time.time()
        
        # 创建所有题目ID的集合，便于快速查找
        all_question_ids = {q.get('id') or q.get('question_id') for q in questions}
        
        # 批量检查每个学生的完成状态
        for student_idx, student in enumerate(students):
            student_id = student.get('id') or student.get('student_id')
            
            try:
                # 🔧 优化：使用批量API一次获取学生的所有OCR结果
                existing_results = api_client.get_student_results(exam_id, student_id)
                completed_question_ids = {
                    result["question_id"] for result in existing_results 
                    if result.get("recognized_text") and result["recognized_text"].strip()
                }
                
                # 找出需要处理的题目
                for question in questions:
                    question_id = question.get('id') or question.get('question_id')
                    
                    if question_id not in completed_question_ids:
                        # 添加到待处理任务
                        pending_tasks.append({
                            'student_id': student_id,
                            'question_id': question_id,
                            'student': student,
                            'question': question
                        })
                        
            except Exception as e:
                # 如果批量检查失败，保守地添加所有任务
                logger.warning(f"批量检查学生 {student_id} 失败: {e}")
                for question in questions:
                    question_id = question.get('id') or question.get('question_id')
                    pending_tasks.append({
                        'student_id': student_id,
                        'question_id': question_id,
                        'student': student,
                        'question': question
                    })
                  
        check_time = time.time() - check_start_time
        total_tasks = len(pending_tasks)
        original_total = len(students) * len(questions)
        skipped_tasks = original_total - total_tasks
        
        st.success(f"✅ 批量检查完成！耗时: {check_time:.1f}秒")
        st.success(f"📊 任务统计: 总计 {original_total}, 已跳过 {skipped_tasks}, 待处理 {total_tasks}")
        
        if total_tasks == 0:
            st.success("🎉 所有任务已完成，无需处理！")
            return
        
        # 2. 创建并发处理函数
        def process_single_task(task):
            """处理单个OCR任务"""
            try:
                student_id = task['student_id']
                question_id = task['question_id']
                question = task['question']
                
                # 获取图片路径
                image_path = api_client.assign_image(exam_id, student_id, question_id)
                if not image_path:
                    return {
                        'success': False,
                        'student_id': student_id,
                        'question_id': question_id,
                        'error': '无法获取图片路径'
                    }
                
                # 检查图片文件
                from pathlib import Path
                img_path = Path(image_path)
                if not img_path.exists():
                    return {
                        'success': False,
                        'student_id': student_id,
                        'question_id': question_id,
                        'error': '图片文件不存在'
                    }
                
                # 读取图片
                with open(img_path, 'rb') as f:
                    img_bytes = f.read()
                
                # 调用OCR
                result = api_client.ocr(
                    img_bytes,
                    exam_id=exam_id,
                    student_id=student_id,
                    question_id=question_id,
                    mode=ocr_mode,
                    question_type=question.get('type', 'unknown')
                )
                
                return {
                    'success': True,
                    'student_id': student_id,
                    'question_id': question_id,
                    'result': result
                }
                
            except Exception as e:
                return {
                    'success': False,
                    'student_id': task['student_id'],
                    'question_id': task['question_id'],
                    'error': str(e)
                }
        
        # 3. 设置并发参数
        MAX_WORKERS = 8  # 并发线程数，可根据系统性能调整
        BATCH_SIZE = 50  # 批次大小
        
        # 4. 创建进度显示
        progress_bar = st.progress(0)
        status_text = st.empty()
        stats_placeholder = st.empty()
        
        # 5. 统计信息
        start_time = time.time()
        completed_tasks = 0
        success_count = 0
        failed_count = 0
        failed_tasks = []
        
        # 6. 分批并发处理
        for batch_start in range(0, total_tasks, BATCH_SIZE):
            batch_end = min(batch_start + BATCH_SIZE, total_tasks)
            batch_tasks = pending_tasks[batch_start:batch_end]
            batch_num = batch_start // BATCH_SIZE + 1
            total_batches = (total_tasks + BATCH_SIZE - 1) // BATCH_SIZE
            
            status_text.text(f"🔄 处理批次 {batch_num}/{total_batches} (任务 {batch_start+1}-{batch_end})")
            
            # 使用ThreadPoolExecutor并发处理当前批次
            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                # 提交所有任务
                futures = {executor.submit(process_single_task, task): task for task in batch_tasks}
                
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






