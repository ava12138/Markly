from __future__ import annotations

"""智慧阅卷页面专用 UI 组件。
从原 ui_components.py 中抽取与阅卷业务直接相关的方法，
保留纯 UI 逻辑，不涉及核心模型或数据库调用。
"""

import logging
from typing import Dict, Optional, Tuple, List
from pathlib import Path

import streamlit as st

from schemas import ExamPaper, Question
from services import SessionManager, ExamService, RecognitionService, GradingService, AuthManager, ResultService, StatsService
from utils.text_utils import latex_formatter

from .base_components import BaseUIComponents

logger = logging.getLogger(__name__)


class GradingUIComponents(BaseUIComponents):
    """智慧阅卷相关 UI 组件集合"""

    # ------------------------------------------------------------------
    # 侧边栏
    # ------------------------------------------------------------------
    @staticmethod
    def create_sidebar(
        *,
        post_paper_selection_hook: Optional[callable] = None
    ) -> Tuple[Optional[ExamPaper], Optional[str], Optional[str], bool]:
        """
        完整侧边栏：环境检查 + 模型配置 + 试卷选择 + [自定义Hook] + 执行按钮
        
        Args:
            post_paper_selection_hook: 在试卷选择后、执行操作前调用的可选函数。
                                       常用于插入学生选择器等依赖于试卷ID的组件。
        """
        st.sidebar.title("操作面板")

        # 模型配置
        ocr_mode, grader_mode = GradingUIComponents._create_model_config_section()

        # 试卷选择
        selected_paper = GradingUIComponents._create_paper_selection_section()
        
        # --- Hook for custom components ---
        if selected_paper and post_paper_selection_hook:
            post_paper_selection_hook()

        # 操作按钮
        start_recognition = GradingUIComponents._create_action_section(selected_paper)

        return selected_paper, ocr_mode, grader_mode, start_recognition

    @staticmethod
    def create_sidebar_without_action() -> Tuple[Optional[ExamPaper], Optional[str], Optional[str]]:
        """不含操作按钮的侧边栏（用于插学生选择器的场景）"""
        st.sidebar.title("操作面板")

        # 模型配置
        ocr_mode, grader_mode = GradingUIComponents._create_model_config_section()

        # 试卷选择
        selected_paper = GradingUIComponents._create_paper_selection_section()

        return selected_paper, ocr_mode, grader_mode

    @staticmethod
    def create_action_section_only(selected_paper: Optional[ExamPaper]) -> bool:
        """仅创建"开始识别"按钮区域"""
        return GradingUIComponents._create_action_section(selected_paper)

    # ------------------------------------------------------------------
    # 私有侧边栏片段
    # ------------------------------------------------------------------

    @staticmethod
    def _create_model_config_section() -> Tuple[str, str]:
        """OCR/LLM 模型下拉选择"""
        ocr_mode = "local"
        grader_mode = "local"

        recognition_model = st.sidebar.selectbox(
            "识别模型",
            ["混合识别", "手写专用", "公式专用", "复杂版面专用"],
            index=0,
            key="recognition_model_selector_sidebar",
        )
        st.session_state["recognition_model_display_sidebar"] = recognition_model

        SessionManager.update_ocr_mode(ocr_mode)
        SessionManager.update_grader_mode(grader_mode)

        return ocr_mode, grader_mode

    @staticmethod
    def _create_paper_selection_section() -> Optional[ExamPaper]:
        """试卷模板选择"""
        st.sidebar.subheader("选择试卷")
        
        # 从会话状态获取已加载的试卷列表
        exams_list = st.session_state.get('all_exams_list', [])

        # 使用已重构的全局试卷选择器
        from ui.global_components import GlobalUIComponents
        selected_exam_id = GlobalUIComponents.create_global_exam_selector(
            exams=exams_list, # 将数据传入组件
            label="选择试卷模板",
            key="grading_paper_selector",
            show_exam_id=True
        )
        
        if not selected_exam_id:
            st.sidebar.warning("暂无可用试卷，请先创建试卷模板。")
            return None
        
        # 从session_state获取试卷对象
        if not st.session_state.exam_papers:
            st.sidebar.warning("`data` 目录无试卷模板，请先创建。")
            return None
        
        # 查找对应的试卷对象
        for paper_id, paper in st.session_state.exam_papers.items():
            if paper_id == selected_exam_id:
                SessionManager.update_selected_paper(selected_exam_id)
                return paper
        
        st.sidebar.warning(f"未找到试卷 {selected_exam_id} 的模板信息")
        return None

    @staticmethod
    def _create_action_section(selected_paper: Optional[ExamPaper]) -> bool:
        st.sidebar.subheader("执行操作")
        if not selected_paper:
            st.sidebar.warning("请先选择一份试卷。")
            return False
        start_recognition = st.sidebar.button(
            "开始识别",
            use_container_width=True,
            disabled=not selected_paper,
            help="对数据库中所有已扫描但未识别的图片进行OCR识别。",
        )
        return start_recognition

    # ------------------------------------------------------------------
    # 主区域（题目展示）
    # ------------------------------------------------------------------
    @staticmethod
    def display_student_grading_ui(
        question: Question, 
        student: Dict, 
        exam_paper: ExamPaper = None, 
        ocr_mode: str = None, # 新增 ocr_mode
        grader_mode: str = None, 
        user_id: int = None,
        key_prefix: str = ""
    ):
        """单道题目的完整展示（图片 + OCR + 答案 + 阅卷结果），布局已与新模式统一"""
        # --- 优化：在组件顶部统一获取数据 ---
        try:
            SessionManager.get_and_cache_single_result(
                exam_id=exam_paper.id,
                student_id=student['id'],
                question_id=question.id,
                key_prefix=key_prefix
            )
        except Exception as e:
            st.error(f"为题目 {question.id} 加载数据时出错: {e}")
            # 即使失败，也继续渲染UI框架
        
        st.markdown("---")

        # --- 统一的头部（无按钮） ---
        st.subheader(f"题目 {question.id} （{question.score}分）")
        with st.container(border=True):
            st.markdown(question.content)

        # --- 统一的主内容区 ---
        col_img, col_ocr, col_preview = st.columns([1, 1, 1])
        with col_img:
            with st.container(height=st.session_state.ui_config.ocr_result_height, border=True):
                # 统一读取会话中的图片URL键为 image_url_{student_id}_{question_id}
                GradingUIComponents._display_question_images(
                    question,
                    student,
                    image_url=st.session_state.get(f"image_url_{student['id']}_{question.id}")
                )
        with col_ocr:
            with st.container(height=st.session_state.ui_config.ocr_result_height, border=True):
                edited_text = GradingUIComponents._display_ocr_results(question, student, key_prefix=key_prefix)
        with col_preview:
            with st.container(height=st.session_state.ui_config.ocr_result_height, border=True):
                GradingUIComponents._display_content_preview(edited_text)

        # --- 统一的答案与评分区 ---
        col_answer, col_grade = st.columns([1, 1])
        with col_answer:
            GradingUIComponents._display_standard_answer(question)
        with col_grade:
            GradingUIComponents._display_grading_result(question, student, exam_paper, grader_mode, user_id, key_prefix=key_prefix)
        
        # --- 统一的页脚（含操作按钮和AI评语详情） ---
        GradingUIComponents._display_question_footer_with_actions(
            question, student, exam_paper, ocr_mode, grader_mode, user_id, key_prefix=key_prefix
        )

    @staticmethod
    def display_question_grading_ui(
        selected_paper: ExamPaper,
        ocr_mode: str,
        grader_mode: str,
        key_prefix: str = ""
    ):
        """
        渲染“按题目阅卷”模式的完整主视图，包括题目选择器和内容区。（由Page层调用）
        """
        # --- 1. 在主内容区创建题目选择器 ---
        selected_question = GradingUIComponents._create_main_area_question_selector(selected_paper)

        # --- 2. 如果有选中的题目，则显示内容 ---
        if selected_question:
            GradingUIComponents.display_question_grading_content(
                selected_paper, selected_question, ocr_mode, grader_mode, key_prefix=key_prefix
            )
        else:
            st.info("请在上方选择一个题目开始阅卷。")

    @staticmethod
    def display_question_grading_content(
        selected_paper: ExamPaper, 
        selected_question: Question, 
        ocr_mode: str, 
        grader_mode: str,
        key_prefix: str = ""
    ):
        """渲染“按题目阅卷”的主内容区域"""
        # 1. 当题目切换时，加载新数据
        GradingUIComponents._load_data_for_selected_question(selected_paper.id, selected_question.id)

        # 2. 获取当前要显示的答卷数据
        answers_data = st.session_state.grading_by_question_mode.get("answers_data", [])
        if not answers_data:
            st.warning("当前题目没有需要批阅的答卷。")
            return
            
        current_index = st.session_state.grading_by_question_mode.get("current_answer_index", 0)
        current_answer = answers_data[current_index]
        
        temp_student_obj = {
            "id": current_answer["student_id"],
            "secret_code": current_answer["secret_code"]
        }
        # UI渲染：直接渲染所有组件
        GradingUIComponents._display_question_header_for_grading_mode(
            selected_question,
            current_answer
        )
        GradingUIComponents._display_navigation_controls()
        
        # --- 优化：统一获取并缓存数据 ---
        try:
            SessionManager.get_and_cache_single_result(
                exam_id=selected_paper.id,
                student_id=temp_student_obj['id'],
                question_id=selected_question.id,
                key_prefix=key_prefix
            )
        except Exception as e:
            st.error(f"为题目 {selected_question.id} 加载数据时出错: {e}")

        GradingUIComponents.display_grading_area_for_question_mode(
            selected_question, 
            temp_student_obj, 
            selected_paper,
            ocr_mode, # 新增
            grader_mode, 
            AuthManager.get_current_user_id(),
            current_answer["image_url"],
            key_prefix=key_prefix
        )
        pass

    @staticmethod
    def display_grading_area_for_question_mode(
        question: Question, 
        student: Dict, 
        selected_paper: ExamPaper,
        ocr_mode: str, # 新增
        grader_mode: str, 
        user_id: int,
        image_url: str,
        key_prefix: str = ""
    ):
        """一个精简版的display_question_ui，只包含阅卷所需的核心组件"""
        col_img, col_ocr, col_preview = st.columns([1, 1, 1])
        with col_img:
            with st.container(height=st.session_state.ui_config.ocr_result_height, border=True):
                # 调用被改造后的图片显示函数，传入image_url
                GradingUIComponents._display_question_images(question, student, image_url=image_url)
        with col_ocr:
            with st.container(height=st.session_state.ui_config.ocr_result_height, border=True):
                edited_text = GradingUIComponents._display_ocr_results(question, student, key_prefix=key_prefix)
        with col_preview:
            with st.container(height=st.session_state.ui_config.ocr_result_height, border=True):
                GradingUIComponents._display_content_preview(edited_text)

        # --- 统一的答案与评分区 ---
        col_answer, col_grade = st.columns([1, 1])
        with col_answer:
            GradingUIComponents._display_standard_answer(question)
        with col_grade:
            GradingUIComponents._display_grading_result(question, student, selected_paper, grader_mode, user_id, key_prefix=key_prefix) # 修正

        # --- 统一的页脚 ---
        GradingUIComponents._display_question_footer_with_actions(
            question, student, selected_paper, ocr_mode, grader_mode, user_id, key_prefix=key_prefix
        )
    # ------------------------------------------------------------------
    # 题目相关交互
    # ------------------------------------------------------------------
    @staticmethod
    def handle_batch_ocr(exam_paper: ExamPaper, student: Dict, ocr_mode: str, user_id: int = None):
        """批量识别当前学生所有题目"""
        with st.spinner("正在批量识别当前学生所有题目..."):
            results = RecognitionService.perform_ocr_for_student_all_questions(exam_paper, student, ocr_mode, user_id)
            # 更新session state中的OCR文本
            for question_id, text in results.items():
                if text is not None:
                    session_key = SessionManager.get_editable_ocr_text_key(student['id'], question_id)
                    st.session_state[session_key] = text
                    # 同步更新 pristine，避免后续 on_change 误判并回滚
                    st.session_state[f"pristine_{session_key}"] = text
            st.success("批量识别完成！")
            return results

    @staticmethod
    def handle_batch_grading(exam_paper: ExamPaper, student: Dict, grader_mode: str, user_id: int = None):
        """批量阅卷当前学生所有题目"""
        with st.spinner("正在批量阅卷当前学生所有题目..."):
            # 1. 构造所有题目的答案字典
            answers_map = {
                q.id: SessionManager.get_ocr_text(student['id'], q.id, key_prefix="student_mode")
                for q in exam_paper.questions
            }
            # 2. 调用已优化的批量阅卷服务
            results = GradingService.perform_batch_grade_for_student(
                exam_paper, student, answers_map, grader_mode, user_id
            )
            # 3. 批量清理缓存
            for q_id in results.keys():
                SessionManager.clear_single_result_from_cache(student['id'], q_id, key_prefix="student_mode")

            st.success("批量阅卷完成！")
            st.rerun() # Rerun to show all new scores at once
        return results

    # ------------------------------------------------------------------
    # 其它工具展示
    # ------------------------------------------------------------------
    @staticmethod
    def display_student_and_paper_info(selected_paper: ExamPaper, display_student: Dict):
        st.header(f"试卷: {selected_paper.name}")
        # 使用自定义HTML组件替代st.info，确保间距正确
        st.html(f"""
        <div style="
            background: #e7f3ff;
            border-left: 4px solid #2196F3;
            border-radius: 4px;
            padding: 1rem;
            margin: 1rem 0;
            color: #0c5460;
            font-size: 1rem;
        ">
            当前显示考生: <strong>{display_student['secret_code']}</strong>
            &nbsp;&nbsp;&nbsp;&nbsp;
            当前考生总分: <strong>{display_student['total_score']}</strong>
        </div>
        """)
        
        # 显示原图片（填空题裁切前图片）
        GradingUIComponents._display_original_image(display_student)

    @staticmethod
    def check_and_display_batch_grading_button(
        selected_paper: ExamPaper,
        display_student: Dict,
        sorted_questions: List[Question],
    ) -> bool:
        if any(
            st.session_state.get(SessionManager.get_editable_ocr_text_key(display_student['id'], q.id))
            for q in sorted_questions
        ):
            return GradingUIComponents.display_grading_button(selected_paper)
        return False

    @staticmethod
    def display_sidebar_student_selector():
        """学生密号选择器（支持前缀过滤），修复了双重更新和列表过长的问题。"""
        if not SessionManager.get_current_exam():
            return

        exam_id = SessionManager.get_current_exam()

        # 初始化 current_exam_id_for_students，防止 AttributeError
        st.session_state.setdefault("current_exam_id_for_students", None)

        # 当试卷切换时，重新获取学生列表并清空状态
        if (st.session_state.current_exam_id_for_students != exam_id or "current_exam_id_for_students" not in st.session_state):
            students = ExamService.list_students(exam_id=exam_id)
            st.session_state.students_map = {s['id']: s for s in students}
            st.session_state.secret_code_map = {s['secret_code']: s['id'] for s in students}
            st.session_state.current_exam_id_for_students = exam_id
            SessionManager.set_current_student(None)
            SessionManager.clear_grading_states() 
            logger.info(f"试卷切换至 {exam_id}, 已重置学生选择。")

        if not st.session_state.get("secret_code_map"):
            st.sidebar.warning("当前试卷下没有找到学生记录。")
            return

        search_input = st.sidebar.text_input(
            "输入学生密号（前缀搜索）",
            value=st.session_state.get("student_search_input", ""),
            key="student_search_input",
            help="可输入密号前几位进行快速过滤，最多显示30条匹配结果。",
        )

        all_codes = (list(st.session_state.secret_code_map.keys()))
        if search_input:
            suggestions = [c for c in all_codes if c.startswith(search_input)][:30]
        else:
            suggestions = all_codes[:30]

        selected_secret_code: Optional[str] = None
        if suggestions:
            select_student = SessionManager.get_current_student()
            current_code = select_student.get("secret_code") if select_student else None
            default_index = suggestions.index(current_code) if current_code in suggestions else 0

            selected_secret_code = st.sidebar.selectbox(
                f"匹配学生 ({len(suggestions)} 条)" if search_input else "选择学生",
                options=suggestions,
                index=default_index,
                key="student_selector"
            )
        else:
            st.sidebar.info("未找到匹配密号。")

        if selected_secret_code:
            selected_id = st.session_state.secret_code_map[selected_secret_code]
            current_student = SessionManager.get_current_student()
            if not current_student or current_student["id"] != selected_id:
                SessionManager.set_current_student(st.session_state.students_map[selected_id])
                logger.info(f"切换到学生: ID={selected_id}, SecretCode={selected_secret_code}")
                SessionManager.load_student_results_to_state(exam_id, selected_id)
                st.rerun()

    @staticmethod
    def display_grading_button(exam_paper: ExamPaper) -> bool:
        """阅卷按钮，对当前学生的所有题目进行评分"""
        return st.button(
            "为当前学生评分",
            key=f"single_student_grade_{exam_paper.id}",
            help=f"对当前学生的所有已识别题目进行评分",
            use_container_width=True,
        )

    # ------------------------------------------------------------------
    # 内部工具函数（图片 / OCR / 预览 / 标准答案 / 阅卷结果）
    # ------------------------------------------------------------------

    @staticmethod
    def _handle_ocr_button_click(student_id: int, question_id: int, exam_paper: ExamPaper, ocr_mode: str, user_id: int, key_prefix: str):
        """“识别”按钮的 on_click 回调函数。"""
        with st.spinner(f"正在识别题目 {question_id}..."):
            try:
                result_data = RecognitionService.recognize_student_question_by_ids(
                    exam_id=exam_paper.id, student_id=student_id, question_id=question_id
                )
                text = result_data.get("text")
                logger.info(f"OCR 识别结果: {text}")
                # 同步更新图片URL到会话缓存，优先使用后端返回的image_url
                image_url = result_data.get("image_url")
                if image_url:
                    st.session_state[f"image_url_{student_id}_{question_id}"] = image_url
                if text is not None:
                    RecognitionService.save_ocr_result(
                        exam_id=exam_paper.id, student_id=student_id, question_id=question_id, text=text, user_id=user_id
                    )
                    SessionManager.set_ocr_text(student_id, question_id, text, key_prefix)
                    st.toast(f"题目 {question_id} 识别完成！")
                else:
                    st.error(f"题目 {question_id} 识别失败，未返回文本。")
            except Exception as e:
                st.error(f"题目 {question_id} 识别时发生错误: {e}")

    @staticmethod
    def _handle_grade_button_click(student_id: int, question_id: int, exam_paper: ExamPaper, grader_mode: str, user_id: int, key_prefix: str):
        """“阅卷”按钮的 on_click 回调函数。"""
        with st.spinner(f"正在阅卷题目 {question_id}..."):
            answer_text = SessionManager.get_ocr_text(student_id, question_id, key_prefix)
            student = {"id": student_id} # 简化student对象，服务层只需要id
            question = next((q for q in exam_paper.questions if q.id == question_id), None)
            
            if not question:
                st.error(f"未找到题目 {question_id} 的信息。")
                return

            grade_item = GradingService.perform_grade_for_student_question(
                exam_paper, student, question, grader_mode, answer_text, user_id
            )
            if grade_item is not None:
                SessionManager.set_score(student_id, question_id, grade_item['score'], key_prefix)
                SessionManager.set_comment(student_id, question_id, grade_item.get('grader_comment', ''), key_prefix)
                st.toast(f"题目 {question_id} 阅卷完成！得分: {grade_item['score']}/{question.score}")
            else:
                st.error(f"题目 {question_id} 阅卷失败！")

    @staticmethod
    def _display_original_image(student: Dict):
        """显示原图片（填空题裁切前图片）"""
        # 使用expander包装原图片展示
        with st.expander("📷 查看原图片（填空题裁切前）", expanded=False):
            # 从会话中获取原图片URL（使用包含学生ID的唯一键）
            original_image_url = st.session_state.get(f"original_image_url_{student['id']}", None)

            # 如果没有，则调用API获取
            if not original_image_url:
                try:
                    original_image_url = ResultService.assign_image(
                        exam_id=st.session_state.selected_exam_id,
                        student_id=student['id'],
                        question_id=1,  # 使用题号1作为占位符，实际会被忽略
                        is_original=True
                    )
                    st.session_state[f"original_image_url_{student['id']}"] = original_image_url
                except Exception as e:
                    st.error(f"加载原图片失败: {e}")
                    return
                
            if original_image_url:
                try:
                    import os
                    base = os.getenv("FASTAPI_BASE", "http://127.0.0.1:8088")
                    if original_image_url.startswith("http"):
                        url = original_image_url
                        st.image(url, use_container_width=True, caption="原图片（填空题裁切前）")
                    elif original_image_url.startswith("/"):
                        st.html(f"<img src=\"{original_image_url}\" style=\"width:100%;height:auto;\" alt=\"原图片（填空题裁切前）\">")
                    else:
                        url = f"{base.rstrip('/')}/{original_image_url.lstrip('/')}"
                        st.image(url, use_container_width=True, caption="原图片（填空题裁切前）")
                except Exception as e:
                    st.error(f"加载原图片失败: {e}")
            else:
                st.info("该学生没有关联的原图片。")

    @staticmethod
    def _display_question_images(question: Question, student: Dict, image_url: Optional[str] = None):
        """显示指定题目的所有图片。优先使用传入的image_url。"""
        st.write("答题卡图片：")
        
        # 优先使用传入的 image_url (新模式)
        if image_url:
            import os
            from pathlib import Path
            from PIL import Image
            base = os.getenv("FASTAPI_BASE", "http://127.0.0.1:8088").rstrip("/")
            local_root = os.getenv("LOCAL_IMAGE_ROOT", "/data/lzx/images").rstrip("/")

            def _to_local_path(u: str) -> str | None:
                if not u:
                    return None
                if u.startswith("http"):
                    idx = u.find("/static/")
                    if idx != -1:
                        rel = u[idx:]
                        return rel.replace("/static", local_root, 1)
                    return None
                elif u.startswith("/static"):
                    return u.replace("/static", local_root, 1)
                else:
                    rel = f"/{u.lstrip('/')}"
                    if rel.startswith("/static"):
                        return rel.replace("/static", local_root, 1)
                    return None

            lp = _to_local_path(image_url)
            if lp and os.path.exists(lp):
                try:
                    img = Image.open(lp)
                    st.image(img, use_container_width=True)
                    return
                except Exception:
                    pass

            if image_url.startswith("http"):
                st.image(image_url, use_container_width=True)
            elif image_url.startswith("/"):
                st.html(f"<img src=\"{image_url}\" style=\"width:100%;height:auto;\" alt=\"答题卡图片\">")
            else:
                url = f"{base}/{image_url.lstrip('/')}"
                st.image(url, use_container_width=True)
            return

        # --- 回退到旧模式的逻辑 ---
        # 从会话中获取当前题目的图片路径（使用包含学生ID的唯一键）
        image_path_str = st.session_state.get(f"current_image_path_{student['id']}_{question.id}", None)

        # 如果没有，则调用API获取
        if not image_path_str:
            try:
                image_url = ResultService.assign_image(
                    exam_id=st.session_state.selected_exam_id,
                    student_id=student['id'],
                    question_id=question.id
                )
                st.session_state[f"current_image_url_{student['id']}_{question.id}"] = image_url
                import os
                base = os.getenv("FASTAPI_BASE", "http://127.0.0.1:8088")
                if image_url.startswith("http"):
                    url = image_url
                    st.image(url, use_container_width=True)
                elif image_url.startswith("/"):
                    st.html(f"<img src=\"{image_url}\" style=\"width:100%;height:auto;\" alt=\"答题卡图片\">")
                else:
                    url = f"{base.rstrip('/')}/{image_url.lstrip('/')}"
                    st.image(url, use_container_width=True)   
            except Exception as e:
                st.error(f"加载图片失败: {e}")
                return
        else:
            try:
                from PIL import Image
                if image_path_str:
                    img = Image.open(image_path_str)
                    st.image(img, use_container_width=True)
                else:
                    st.info("该题目没有关联的图片。")
            except Exception as e:
                st.error(f"加载图片失败: {e}")

    @staticmethod
    def _display_ocr_results(question: Question, student: Dict, key_prefix: str = "") -> str:
        """显示可编辑的OCR结果文本区域 (已重构为使用单一状态键，解决StreamlitAPIException)。"""
        # 1. 统一使用一个主状态键
        session_key = SessionManager.get_editable_ocr_text_key(student["id"], question.id, key_prefix)
        pristine_key = f"pristine_{session_key}"

        # 2. 确保主数据状态和它的"原始"副本存在
        # (这通常由 get_and_cache_single_result 提前完成)
        if session_key not in st.session_state:
            # Fallback initialization, although get_and_cache_single_result should prevent this
            st.session_state[session_key] = ""
        if pristine_key not in st.session_state:
            st.session_state[pristine_key] = st.session_state[session_key]

        # 3. 渲染文本区域，直接绑定到主状态键
        # Streamlit 会自动从 st.session_state[session_key] 读取初始值
        # 并在用户输入时自动更新 st.session_state[session_key]
        st.text_area(
            "识别结果（可编辑）",
            key=session_key,  # Directly bind to the main data key
            height=st.session_state.ui_config.ocr_result_height - 50,
            on_change=GradingUIComponents._handle_ocr_text_change,
            args=(student["id"], question.id, key_prefix)
        )

        # 4. 之前的所有手动同步代码都已不再需要，此处的逻辑已由Streamlit自动处理

        # 5. 函数返回当前状态的值
        return st.session_state.get(session_key, "")

    @staticmethod
    def _handle_ocr_text_change(student_id: int, question_id: int, key_prefix: str):
        """当OCR文本框内容改变时调用的回调函数（已适配key_prefix）。"""
        session_key = SessionManager.get_editable_ocr_text_key(student_id, question_id, key_prefix)
        pristine_key = f"pristine_{session_key}"

        current_text = st.session_state.get(session_key, "")
        original_text = st.session_state.get(pristine_key, "")

        if current_text != original_text:
            try:
                exam_id = SessionManager.get_current_exam_id()
                user_id = AuthManager.get_current_user_id()
                RecognitionService.record_ocr(
                    exam_id=exam_id,
                    student_id=student_id,
                    question_id=question_id,
                    text=current_text,
                    user_id=user_id,
                )
                st.session_state[pristine_key] = current_text
                st.toast(f"题目 {question_id} 的修改已保存！")
                logger.info(f"OCR文本已通过on_change保存: S={student_id}, Q={question_id}, Prefix={key_prefix}")
            except Exception as e:
                logger.error(f"通过 on_change 保存OCR文本失败: {e}", exc_info=True)
                st.error(f"保存失败: {e}")

    @staticmethod
    def _display_content_preview(text: str):
        """
        显示格式化后的内容预览，针对LaTeX格式优化行间距显示。
        
        Args:
            text: 要显示的文本内容，通常包含LaTeX格式
        """
        st.markdown("**内容预览**")
        if text and text.strip():
            # 处理LaTeX文本的行间距问题
            # 将单个换行符替换为双换行符，确保markdown正确显示行间距
            formatted_text = text.replace('\n', '\n\n')
            
            # 检查是否包含LaTeX数学公式
            if '$' in text or '\\' in text:
                # 对于包含LaTeX的内容，使用优化渲染
                try:
                    st.markdown(formatted_text, unsafe_allow_html=False)
                except Exception:
                    # 如果LaTeX渲染失败，回退到普通文本显示
                    st.text(text)
            else:
                # 普通文本直接显示
                st.markdown(formatted_text)
        else:
            st.info("暂无内容")

    @staticmethod
    def _display_standard_answer(question: Question):
        """显示标准答案"""
        st.markdown("**标准答案与解析**")
        with st.container(border=True, height=200):
            if question.standard_answer:
                formatted_answer = latex_formatter(question.standard_answer, question.question_type)
                st.info(f"**答案:** {formatted_answer}")
            else:
                st.info("**答案:** 未提供")

            if question.explanation:
                st.caption(f"**解析:** {question.explanation}")
            else:
                st.caption("**解析:** 未提供")

    @staticmethod
    def _is_innovative_by_comment(comment: Optional[str]) -> bool:
        """
        根据评语关键词判断是否为创新解法。

        Args:
            comment: AI评语文本

        Returns:
            若包含表征“方法不同但数学等价”的关键词则返回True，否则False。
        """
        if not comment:
            return False
        import re
        text = str(comment)
        patterns = [
            r"(采用|使用|运用).{0,10}不同.{0,10}方法",
            r"(表达|形式).{0,6}(略)?有不同",
            r"数学(上)?(.{0,6})?(等价|一致)",
            r"(思路|解法).{0,8}不同.{0,8}(等价|一致)",
            r"等价的",
            r"\bequivalent\b",
            r"different approach.*equivalent",
        ]
        return any(re.search(p, text, re.IGNORECASE) for p in patterns)

    @staticmethod
    def _display_grading_result(
        question: Question, student: Dict, exam_paper: ExamPaper, grader_mode: str, user_id: int = None, key_prefix: str = ""
    ):
        """
        显示单题的阅卷结果 - 支持对比和编辑。
        数据已由上层组件预加载到会话中。
        """
        st.markdown("**批阅结果**")
        
        # 简化：不再需要从数据库获取AI评分数据，因为 get_and_cache_single_result 已经处理
        
        # 人工评阅分数是静态的，只在首次加载时获取一次
        manual_score_key = SessionManager.get_manual_score_key(student["id"], question.id, key_prefix)
        if manual_score_key not in st.session_state:
            try:
                secret_code = SessionManager.get_student_code(student['id'])
                manual_score = ResultService.get_student_manual_score(
                    st.session_state.selected_exam_id, secret_code, question.id
                )
                if manual_score is not None:
                    st.session_state[manual_score_key] = manual_score
            except Exception as e:
                logger.error(f"获取学生 {student['id']} 题目 {question.id} 人工分数失败: {e}")
        
        ai_score = SessionManager.get_score(student["id"], question.id, key_prefix)
        comment = st.session_state.get(SessionManager.get_comment_key(student["id"], question.id, key_prefix))
        manual_score = SessionManager.get_manual_score(student["id"], question.id, key_prefix)
        with st.container(border=True, height=200):
            col1, col2, col3, col4 = st.columns([1, 1, 1, 1])
            with col1:
                st.metric("AI评分", f"{ai_score or 0} / {question.score}")
            with col2:
                st.metric("人工评分", f"{manual_score or 0} / {question.score}")
            with col3:
                is_innovative = (
                    (
                        float(ai_score or 0) == 15.0 and float(manual_score or 0) == 15.0
                    ) or (
                        float(ai_score or 0) == 15.0 and float(manual_score or 0) == 14.0
                    )
                ) and GradingUIComponents._is_innovative_by_comment(comment)
                if is_innovative:
                    st.html('<div style="height: 10px;"></div>')
                    st.html(
                        """
                        <div style="width:100%;height:38px;display:flex;align-items:center;justify-content:center;">
                          <span style="background:#fff3cd;color:#fd7e14;border:1px solid #ffe8a1;padding:6px 10px;border-radius:12px;font-weight:600;">✨ 创新解法</span>
                        </div>
                        """
                    )
                else:
                    st.empty()
            with col4:
                if ai_score is not None:
                    st.html('<div style="height: 10px;"></div>')
                    if st.button("编辑AI分数", key=f"{key_prefix}_edit_ai_score_{student['id']}_{question.id}"):
                        st.session_state[f"{key_prefix}_show_edit_ai_score_{student['id']}_{question.id}"] = True
            
            # 编辑弹窗
            if st.session_state.get(f"{key_prefix}_show_edit_ai_score_{student['id']}_{question.id}", False):
                st.markdown("---")
                edit_score_key = f"{key_prefix}_edit_score_{student['id']}_{question.id}"
                new_score = st.number_input(
                    "修改AI分数",
                    min_value=0.0,
                    max_value=float(question.score),
                    value=float(ai_score or 0),
                    step=0.5,
                    format="%.1f",
                    key=edit_score_key
                )
                col_save, col_cancel = st.columns([1, 1])
                with col_save:
                    if st.button("保存", key=f"{key_prefix}_save_ai_score_{student['id']}_{question.id}"):
                        try:
                            GradingService.update_ai_score(
                                exam_paper.id, student['id'], question.id, new_score, user_id, comment=comment
                            )
                            # SessionManager.set_score(student['id'], question.id, new_score, key_prefix=key_prefix)
                            SessionManager.clear_single_result_from_cache(student['id'], question.id, key_prefix=key_prefix)
                            st.session_state[f"{key_prefix}_show_edit_ai_score_{student['id']}_{question.id}"] = False
                            st.toast(f"AI分数已更新为: {new_score}") # 改为toast
                            st.rerun()
                        except Exception as e:
                            st.error(f"更新分数失败: {e}")
                with col_cancel:
                    if st.button("取消", key=f"{key_prefix}_cancel_ai_score_{student['id']}_{question.id}"):
                        st.session_state[f"{key_prefix}_show_edit_ai_score_{student['id']}_{question.id}"] = False
                        st.rerun()
            
            if comment:
                st.info(f"**AI评阅:** {comment}")
            else:
                st.info("无AI评语")

    @staticmethod
    def _create_main_area_question_selector(selected_paper: ExamPaper) -> Optional[Question]:
        """
        在主内容区创建题目选择器。
        返回用户选择的题目对象。
        """
        mode_state = st.session_state.grading_by_question_mode
        
        # --- 自动选择默认题目逻辑 (与之前相同) ---
        if mode_state.get("current_exam_id") != selected_paper.id:
            if selected_paper.questions:
                first_question = sorted(selected_paper.questions, key=lambda q: q.id)[0]
                mode_state["current_question_id"] = first_question.id
            else:
                mode_state["current_question_id"] = None
            mode_state["current_exam_id"] = selected_paper.id

        questions = sorted(selected_paper.questions, key=lambda q: q.id)
        question_options = {q.id: f"题目 {q.id} - {q.content[:30]}..." for q in questions}
        
        question_ids = list(question_options.keys())
        current_question_id = mode_state.get("current_question_id")
        default_index = question_ids.index(current_question_id) if current_question_id in question_ids else 0
        
        st.subheader("选择题目")
        selected_question_id = st.selectbox(
            "选择需要批阅的题目",
            options=question_ids,
            format_func=lambda q_id: f"题目 {q_id}",
            index=default_index,
            key="main_area_question_selector"
        )
        
        if mode_state.get("current_question_id") != selected_question_id:
            mode_state["current_question_id"] = selected_question_id
            st.rerun()

        return next((q for q in questions if q.id == selected_question_id), None)
        
    @staticmethod
    def _display_question_header_for_grading_mode(question: Question, current_answer: Dict):
        """
        为“按题目阅卷”模式显示题目头部信息（含分数）和完整内容。
        """
        # 在Subheader中增加分值显示
        st.subheader(f"题目 {question.id} （{question.score}分）")
        
        with st.container(border=True):
            st.markdown(question.content)

        st.info(f"当前正在批阅学生: **{current_answer['secret_code']}**")

    # ------------------------------------------------------------------
    # 按题目阅卷的私有辅助函数
    # ------------------------------------------------------------------

    @staticmethod
    def _load_data_for_selected_question(exam_id: str, question_id: int):
        """当用户选择新题目或新试卷时，加载或重新加载数据"""
        mode_state = st.session_state.grading_by_question_mode
        
        # 获取分数与文本筛选参数
        score_filter = mode_state.get("score_filter")
        text_filter = mode_state.get("text_filter")
        # 增强的加载条件：试卷或题目已更改，或数据尚未加载，或分数筛选条件改变
        # 使用新的支持进度恢复的数据加载方法
        GradingUIComponents._load_answers_for_question(exam_id, question_id, score_filter, text_filter)


    @staticmethod
    def _load_answers_for_question(exam_id: str, question_id: int, score_filter: Optional[float] = None, text_filter: Optional[str] = None):
        """
        为指定题目加载答案数据，支持进度恢复
        
        Args:
            exam_id: 试卷ID
            question_id: 题目ID
            score_filter: 分数筛选条件
            text_filter: 文本筛选条件
        """
        mode_state = st.session_state.grading_by_question_mode
        
        # 检查是否需要重新加载数据
        need_reload = (
            mode_state.get("current_exam_id_loaded_for") != exam_id or
            mode_state.get("current_question_id_loaded_for") != question_id or
            mode_state.get("last_score_filter") != score_filter or
            mode_state.get("last_text_filter") != text_filter
        )
        
        if need_reload:
            # 尝试恢复进度
            from services.session_service import SessionManager
            progress_restored = SessionManager.restore_grading_progress(exam_id, question_id, score_filter, text_filter)
            
            # 确定起始页码
            start_page = mode_state.get("current_page_num", 1) if progress_restored else 1
            
            with st.spinner("正在加载题目数据..."):
                try:
                    # 构造统一的参数字典并调用一次接口
                    params = {
                        "page": start_page,
                        "page_size": 50
                    }
                    if score_filter is not None:
                        params["score"] = score_filter
                    if text_filter:
                        params["text_filter"] = text_filter
                    response = ResultService.get_results_by_questions(
                        exam_id,
                        question_id,
                        **params
                    )

                    mode_state["answers_data"] = response.get("answers", [])
                    mode_state["pagination_info"] = response.get("pagination", {})
                    mode_state["current_exam_id_loaded_for"] = exam_id
                    mode_state["current_question_id_loaded_for"] = question_id
                    mode_state["last_score_filter"] = score_filter
                    mode_state["last_text_filter"] = text_filter
                    mode_state["total_pages"] = response.get("pagination", {}).get("total_pages", 0)
                    
                    # 如果没有恢复进度，则重置到第一个答案
                    if not progress_restored:
                        mode_state["current_answer_index"] = 0
                        mode_state["current_page_num"] = 1
                    
                    st.rerun()
                except Exception as e:
                    st.error(f"加载题目数据失败: {e}")
                    mode_state["answers_data"] = []
                    mode_state["pagination_info"] = {}
                    mode_state["current_exam_id_loaded_for"] = exam_id
                    mode_state["current_question_id_loaded_for"] = question_id
                    mode_state["last_score_filter"] = score_filter


    @staticmethod
    def _display_navigation_controls():
        """显示上一份/下一份导航按钮和进度，支持键盘方向键导航"""
        import streamlit.components.v1 as components
        
        mode_state = st.session_state.grading_by_question_mode
        current_index = mode_state["current_answer_index"]
        total_in_page = len(mode_state["answers_data"])
        total_records = mode_state.get("pagination_info", {}).get("total_records", 0)
        
        if total_records == 0:
            return

        # 计算全局索引
        current_page = mode_state["current_page_num"]
        page_size = mode_state.get("pagination_info", {}).get("page_size", 50)
        global_index = (current_page - 1) * page_size + current_index + 1

        # 保存当前进度
        exam_id = mode_state.get("current_exam_id_loaded_for")
        question_id = mode_state.get("current_question_id_loaded_for")
        score_filter = mode_state.get("score_filter")
        text_filter = mode_state.get("text_filter")
        
        if exam_id and question_id:
            from services.session_service import SessionManager
            SessionManager.save_grading_progress(
                exam_id=exam_id,
                question_id=question_id,
                page_num=current_page,
                answer_index=current_index,
                score_filter=score_filter,
                text_filter=text_filter
            )

        # 添加键盘事件监听器
        keyboard_js = """
        <script>
        // 移除之前的事件监听器（如果存在）
        if (window.gradingKeyboardHandler) {
            document.removeEventListener('keydown', window.gradingKeyboardHandler);
        }
        
        // 定义键盘事件处理函数
        window.gradingKeyboardHandler = function(event) {
            // 只在没有输入框获得焦点时响应键盘事件
            if (document.activeElement.tagName === 'INPUT' || 
                document.activeElement.tagName === 'TEXTAREA' ||
                document.activeElement.contentEditable === 'true') {
                return;
            }
            
            if (event.key === 'ArrowLeft') {
                event.preventDefault();
                // 设置session state标记，触发重新运行
                if (window.parent && window.parent.document) {
                    // 尝试触发按钮点击
                    const buttons = window.parent.document.querySelectorAll('button');
                    for (let btn of buttons) {
                        if (btn.textContent.includes('⬅️ 上一条') && !btn.disabled) {
                            btn.click();
                            break;
                        }
                    }
                }
            } else if (event.key === 'ArrowRight') {
                event.preventDefault();
                // 设置session state标记，触发重新运行
                if (window.parent && window.parent.document) {
                    // 尝试触发按钮点击
                    const buttons = window.parent.document.querySelectorAll('button');
                    for (let btn of buttons) {
                        if (btn.textContent.includes('下一条 ➡️') && !btn.disabled) {
                            btn.click();
                            break;
                        }
                    }
                }
            }
        };
        
        // 添加事件监听器到document和父窗口
        document.addEventListener('keydown', window.gradingKeyboardHandler);
        
        // 尝试在父窗口添加监听器
        try {
            if (window.parent && window.parent.document && window.parent !== window) {
                window.parent.document.addEventListener('keydown', window.gradingKeyboardHandler);
            }
        } catch(e) {
            console.log('Cannot access parent document due to CORS policy');
        }
        
        // 设置焦点到iframe以确保能接收键盘事件
        window.focus();
        </script>
        """
        
        # 渲染键盘监听器（隐藏的组件）
        components.html(keyboard_js, height=0)

        # 创建导航控制区域 - 三列布局：上一条 | 进度+跳转(居中) | 下一条
        col1, col2, col3 = st.columns([1, 2, 1])
        
        with col1:
            # 使用容器来实现垂直居中
            st.html("<div style='height: 60px; display: flex; align-items: center;'>")
            prev_disabled = (current_index == 0 and current_page == 1)
            if st.button("⬅️ 上一条", use_container_width=True, disabled=prev_disabled, key="nav_prev_btn"):
                GradingUIComponents._navigate_to_previous()
            st.html("</div>")
        
        with col2:
            # 跳转功能 - 使用与输入框相同的列宽比例
            jump_col1, jump_col2, jump_col3 = st.columns([0.5, 3, 0.5])
            with jump_col2:
                # 进度显示 - 调整宽度与下面的输入框匹配
                st.html(
                    f"""
                    <div style='
                        text-align: center; 
                        font-size: 16px; 
                        font-weight: bold; 
                        color: #1f77b4; 
                        background-color: #f0f8ff; 
                        padding: 6px 12px; 
                        border-radius: 6px; 
                        border: 2px solid #1f77b4; 
                        margin-bottom: 8px;
                        width: 100%;
                        box-sizing: border-box;
                    '>
                        进度: {global_index} / {total_records} 
                    </div>
                    """
                )
                
                target_index = st.number_input(
                    "跳转到",
                    min_value=1,
                    max_value=total_records,
                    value=global_index,
                    step=1,
                    key="jump_to_index",
                    help="输入要跳转到的答卷序号",
                    label_visibility="collapsed"
                )
                
                if st.button("跳转", use_container_width=True, key="nav_jump_btn"):
                    GradingUIComponents._jump_to_index(target_index)
        
        with col3:
            # 使用容器来实现垂直居中
            st.html("<div style='height: 60px; display: flex; align-items: center;'>")
            next_disabled = (current_index == total_in_page - 1 and current_page * page_size >= total_records)
            if st.button("下一条 ➡️", use_container_width=True, disabled=next_disabled, key="nav_next_btn"):
                GradingUIComponents._navigate_to_next()
            st.html("</div>")

    @staticmethod
    def _navigate_to_previous():
        """处理"上一条"按钮逻辑"""
        mode_state = st.session_state.grading_by_question_mode
        
        if mode_state["current_answer_index"] > 0:
            mode_state["current_answer_index"] -= 1
        else:
            # 需要加载上一页
            prev_page = mode_state["current_page_num"] - 1
            if prev_page > 0:
                with st.spinner("正在加载上一页..."):
                    # 获取筛选参数
                    score_filter = mode_state.get("score_filter")
                    text_filter = mode_state.get("text_filter")

                    # 构造统一的参数字典
                    params = {
                        "page": prev_page,
                        "page_size": 50
                    }
                    if score_filter is not None:
                        params["score"] = score_filter
                    if text_filter:
                        params["text_filter"] = text_filter

                    # 统一调用一次接口
                    response = ResultService.get_results_by_questions(
                        mode_state["current_exam_id_loaded_for"],
                        mode_state["current_question_id_loaded_for"],
                        **params
                    )
                    
                    mode_state["answers_data"] = response.get("answers", [])
                    mode_state["pagination_info"] = response.get("pagination", {})
                    mode_state["current_page_num"] = prev_page
                    mode_state["current_answer_index"] = len(mode_state["answers_data"]) - 1
        st.rerun()

    @staticmethod
    def _navigate_to_next():
        """处理"下一条"按钮逻辑"""
        mode_state = st.session_state.grading_by_question_mode
        
        if mode_state["current_answer_index"] < len(mode_state["answers_data"]) - 1:
            mode_state["current_answer_index"] += 1
        else:
            # 需要加载下一页
            next_page = mode_state["current_page_num"] + 1
            if next_page <= mode_state["total_pages"]:
                with st.spinner("正在加载下一页..."):
                    # 获取筛选参数
                    score_filter = mode_state.get("score_filter")
                    text_filter = mode_state.get("text_filter")

                    # 构造统一的参数字典
                    params = {
                        "page": next_page,
                        "page_size": 50
                    }
                    if score_filter is not None:
                        params["score"] = score_filter
                    if text_filter:
                        params["text_filter"] = text_filter

                    # 统一调用一次接口
                    response = ResultService.get_results_by_questions(
                        mode_state["current_exam_id_loaded_for"],
                        mode_state["current_question_id_loaded_for"],
                        **params
                    )
                    
                    mode_state["answers_data"] = response.get("answers", [])
                    mode_state["pagination_info"] = response.get("pagination", {})
                    mode_state["current_page_num"] = next_page
                    mode_state["current_answer_index"] = 0
        st.rerun()

    @staticmethod
    def _jump_to_index(target_global_index: int):
        """
        跳转到指定的全局索引位置
        
        Args:
            target_global_index: 目标全局索引（从1开始）
        """
        mode_state = st.session_state.grading_by_question_mode
        total_records = mode_state.get("pagination_info", {}).get("total_records", 0)
        page_size = mode_state.get("pagination_info", {}).get("page_size", 50)
        
        if target_global_index < 1 or target_global_index > total_records:
            st.error(f"跳转索引超出范围: {target_global_index}，有效范围: 1-{total_records}")
            return
        
        # 计算目标页码和页内索引
        target_page = ((target_global_index - 1) // page_size) + 1
        target_index_in_page = (target_global_index - 1) % page_size
        
        current_page = mode_state["current_page_num"]
        
        # 如果需要切换页面，先加载目标页面
        if target_page != current_page:
            with st.spinner(f"正在跳转到第{target_page}页..."):
                # 获取筛选参数
                score_filter = mode_state.get("score_filter")
                text_filter = mode_state.get("text_filter")
                
                try:
                    # 构造统一的参数字典
                    params = {
                        "page": target_page,
                        "page_size": page_size
                    }
                    if score_filter is not None:
                        params["score"] = score_filter
                    if text_filter:
                        params["text_filter"] = text_filter

                    # 统一调用一次接口
                    response = ResultService.get_results_by_questions(
                        mode_state["current_exam_id_loaded_for"], 
                        mode_state["current_question_id_loaded_for"], 
                        **params
                    )
                    
                    mode_state["answers_data"] = response.get("answers", [])
                    mode_state["pagination_info"] = response.get("pagination", {})
                    mode_state["current_page_num"] = target_page
                    
                except Exception as e:
                    st.error(f"跳转失败: {e}")
                    return
        
        # 设置页内索引
        if target_index_in_page < len(mode_state["answers_data"]):
            mode_state["current_answer_index"] = target_index_in_page
            st.success(f"已跳转到第 {target_global_index} 份答卷")
            st.rerun()
        else:
            st.error(f"目标页面数据不足，无法跳转到索引 {target_index_in_page}")

    @staticmethod
    def _display_question_footer_with_actions(
        question: Question, 
        student: Dict, 
        exam_paper: ExamPaper,
        ocr_mode: str,
        grader_mode: str,
        user_id: int,
        key_prefix: str = ""
    ):
        """
        一个可复用的函数，用于在两个模式下显示包含操作按钮和AI评语详情的页脚。
        这确保了布局和对齐的一致性。
        """
        # 将按钮和AI评语详情放在同一行的新列布局中
        col_actions, col_expander = st.columns([1, 1])

        with col_actions:
            # 使用内嵌的列来创建按钮
            col_ocr_btn, col_grade_btn = st.columns(2)
            with col_ocr_btn:
                st.button(
                    "识别", 
                    key=f"{key_prefix}_footer_ocr_{student['id']}_{question.id}", 
                    use_container_width=True,
                    on_click=GradingUIComponents._handle_ocr_button_click,
                    args=(student['id'], question.id, exam_paper, ocr_mode, user_id, key_prefix)
                )
            with col_grade_btn:
                st.button(
                    "阅卷", 
                    key=f"{key_prefix}_footer_grade_{student['id']}_{question.id}", 
                    use_container_width=True,
                    on_click=GradingUIComponents._handle_grade_button_click,
                    args=(student['id'], question.id, exam_paper, grader_mode, user_id, key_prefix)
                )
            
        with col_expander:
            comment = st.session_state.get(SessionManager.get_comment_key(student["id"], question.id, key_prefix))
            if comment:
                with st.expander("🔎 放大查看AI评阅详情", expanded=False):
                    st.info(f"**AI评阅:** {comment}")
            else:
                # 留白以对齐
                pass

    @staticmethod
    def display_manual_grading_sidebar():
        """人工阅卷侧边栏：按分数清理控件"""
        st.sidebar.subheader("🗑️ 按分数清理")
        mode_state = st.session_state.get("grading_by_question_mode", {})
        exam_id = st.session_state.get("selected_exam_id")
        question_id = mode_state.get("current_question_id_loaded_for")
        score_filter = mode_state.get("score_filter")

        clear_recognition = st.sidebar.checkbox(
            "同时清除识别内容",
            key="sidebar_clear_recognition",
            value=False,
            help="勾选后将同时清除OCR识别内容，不勾选则只清除评分"
        )

        disabled = False
        help_text = "清理当前题号下等于筛选分数的评分/识别内容"
        if not exam_id:
            disabled = True
            help_text += "（请先选择试卷）"
        elif not question_id:
            disabled = True
            help_text += "（请先选择题目）"
        elif score_filter is None:
            disabled = True
            help_text += "（请先设置分数筛选）"

        if st.sidebar.button(
            "按分数清理",
            key="sidebar_clear_by_score_btn",
            use_container_width=True,
            disabled=disabled,
            help=help_text
        ):
            GradingUIComponents._handle_clear_by_score(exam_id, int(question_id), float(score_filter), clear_recognition)

    @staticmethod
    def _handle_clear_by_score(exam_id: str, question_id: int, score: float, clear_recognition: bool = False):
        """处理“按分数清理”按钮点击事件"""
        if score is None:
            st.warning("请先在页面上设置分数筛选后再进行清理。")
            return
        try:
            with st.spinner("正在按分数清理..."):
                result = StatsService.clear_by_question_and_score(exam_id, question_id, score, clear_recognition)
                affected_count = result.get("affected_count", 0)
                clear_type = "识别内容和评分" if clear_recognition else "评分"
                st.success(f"✅ 已清理 {affected_count} 条记录的{clear_type}（题号 {question_id}，分数 {score}）")
                st.rerun()
        except Exception as e:
            logger.error(f"按分数清理失败: {e}")
            st.error(f"❌ 清理失败: {e}")
            st.rerun()
            st.rerun()

    # ------------------------------------------------------------------
    # 质检审核相关UI组件
    # ------------------------------------------------------------------

    @staticmethod
    def display_quality_inspection_sidebar(selected_paper):
        """
        质检审核页面的侧边栏，用于筛选需要审核的学生
        
        Args:
            selected_paper: 选中的试卷对象
            
        Returns:
            Tuple[Optional[str], List[int], List[int], List[str]]: 
            (对比类型, 对比标志列表, 题目ID列表, 学生密号列表)
        """
        st.sidebar.subheader("🔍 质检筛选条件")
        
        # 对比类型选择
        comparison_type = st.sidebar.selectbox(
            "对比类型",
            options=["total", "item"],
            format_func=lambda x: "总分对比" if x == "total" else "单题对比",
            key="quality_comparison_type"
        )
        
        # 对比标志选择（使用正确的数值类别）
        compare_flags = st.sidebar.multiselect(
            "筛选标志",
            options=[0, 1, 2, 3],
            format_func=lambda x: {
                0: "不一致",
                1: "一致", 
                2: "阈值内",
                3: "异常"
            }.get(x, str(x)),
            default=[0],  # 默认选择不一致
            key="quality_compare_flags"
        )
        
        # 题目选择（仅在单题对比时显示，使用selectbox）
        question_ids = []
        if comparison_type == "item" and selected_paper and selected_paper.questions:
            questions = sorted(selected_paper.questions, key=lambda q: q.id)
            question_options = {q.id: f"题目 {q.id}" for q in questions}
            
            selected_question_ids = st.sidebar.multiselect(
                "选择题目",
                options=list(question_options.keys()),
                format_func=lambda q_id: question_options[q_id],
                key="quality_question_ids"
            )
            question_ids = selected_question_ids
        
        # 学生密号筛选（改为单个输入框）
        secret_codes = []
        secret_input = st.sidebar.text_input(
            "学生密号（多个用逗号分隔）",
            placeholder="例如: 001,002,003",
            key="quality_secret_codes"
        )
        if secret_input.strip():
            secret_codes = [x.strip() for x in secret_input.split(",") if x.strip()]
        
        return comparison_type, compare_flags, question_ids, secret_codes

    @staticmethod
    def display_quality_inspection_student_selector(exam_id: str, comparison_type: str, 
                                                   compare_flags: List[int], question_ids: List[int], 
                                                   secret_codes: List[str]):
        """
        质检审核页面的学生选择器，基于质检条件筛选学生
        
        Args:
            exam_id: 考试ID
            comparison_type: 对比类型
            compare_flags: 对比标志列表（数值类型）
            question_ids: 题目ID列表
            secret_codes: 学生密号列表
        """
        if not compare_flags:
            st.sidebar.warning("请选择至少一个筛选标志")
            return
        
        # 获取质检对比数据
        try:
            result = ResultService.get_results_by_comparison(
                exam_id=exam_id,
                comparison_type=comparison_type,
                compare_flags=compare_flags,
                question_ids=question_ids,
                secret_codes=secret_codes,
                page=1,
                page_size=100  # 获取更多数据用于选择
            )
            
            if not result or not result.get("students"):
                st.sidebar.info("未找到符合条件的学生")
                return
            
            students = result["students"]
            
            # 构建学生选择器
            student_options = {}
            for student in students:
                flags_str = ", ".join(student.get('comparison_flags', []))
                display_name = f"{student['secret_code']} ({flags_str})"
                student_options[student['id']] = {
                    'display_name': display_name,
                    'secret_code': student['secret_code'],
                    'data': student
                }
            
            if student_options:
                current_student = SessionManager.get_current_student()
                current_id = current_student.get('id') if current_student else None
                default_index = 0
                
                student_ids = list(student_options.keys())
                if current_id in student_ids:
                    default_index = student_ids.index(current_id)
                
                selected_id = st.sidebar.selectbox(
                    f"质检学生 ({len(students)} 个)",
                    options=student_ids,
                    format_func=lambda sid: student_options[sid]['display_name'],
                    index=default_index,
                    key="quality_student_selector"
                )
                
                if selected_id and (not current_student or current_student['id'] != selected_id):
                    selected_student = student_options[selected_id]['data']
                    SessionManager.set_current_student(selected_student)
                    logger.info(f"质检审核切换到学生: ID={selected_id}, SecretCode={selected_student['secret_code']}")
                    SessionManager.load_student_results_to_state(exam_id, selected_id)
                    st.rerun()
                    
        except Exception as e:
            logger.error(f"获取质检对比数据失败: {e}")
            st.sidebar.error(f"加载数据失败: {e}")
