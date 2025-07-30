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
from utils.session_manager import SessionManager
from utils.text_processor import latex_formatter
from utils.api_client import api_client
from utils.auth_manager import auth_manager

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
        st.sidebar.subheader("配置模型")

        current_ocr_mode = st.session_state.get("current_ocr_mode")
        current_grader_mode = st.session_state.get("current_grader_mode")

        # 从 SessionManager 获取可用模式
        available_modes = SessionManager.get_available_modes()
        ocr_modes = available_modes.get("ocr_modes", [])
        grader_modes = available_modes.get("grader_modes", [])

        ocr_mode = st.sidebar.selectbox(
            "选择OCR识别方式",
            ocr_modes,
            index=ocr_modes.index(current_ocr_mode) if current_ocr_mode in ocr_modes else 0,
        )
        grader_mode = st.sidebar.selectbox(
            "选择LLM阅卷方式",
            grader_modes,
            index=grader_modes.index(current_grader_mode) if current_grader_mode in grader_modes else 0,
        )

        SessionManager.update_ocr_mode(ocr_mode)
        SessionManager.update_grader_mode(grader_mode)

        return ocr_mode, grader_mode

    @staticmethod
    def _create_paper_selection_section() -> Optional[ExamPaper]:
        """试卷模板选择"""
        st.sidebar.subheader("选择试卷")
        if not st.session_state.exam_papers:
            st.sidebar.warning("`data` 目录无试卷模板，请先创建。")
            return None

        paper_options = {pid: p.name for pid, p in st.session_state.exam_papers.items()}
        selected_paper_id = st.sidebar.selectbox(
            "选择试卷模板",
            options=list(paper_options.keys()),
            format_func=lambda pid: f"{paper_options[pid]} ({pid})",
            key="paper_selector",
        )
        SessionManager.update_selected_paper(selected_paper_id)
        return st.session_state.exam_papers.get(selected_paper_id)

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
    def display_question_ui(question: Question, student: Dict):
        """单道题目的完整展示（图片 + OCR + 答案 + 阅卷结果）"""
        st.markdown("---")

        col_title, col_single_ocr, col_single_grade = st.columns([2.5, 1, 1])
        with col_title:
            st.subheader(f"题目 {question.id} （{question.score}分）")
        with col_single_ocr:
            st.write("")
            single_ocr_clicked = st.button(
                "识别",
                key=f"single_ocr_{question.id}",
                use_container_width=True,
                help=f"识别题目{question.id}",
            )
        with col_single_grade:
            st.write("")
            single_grade_clicked = st.button(
                "阅卷",
                key=f"single_grade_{question.id}",
                use_container_width=True,
                help=f"阅卷题目{question.id}",
            )

        if single_ocr_clicked:
            st.session_state[f"single_ocr_request_{question.id}"] = True
        if single_grade_clicked:
            st.session_state[f"single_grade_request_{question.id}"] = True

        with st.container(border=True):
            st.markdown(question.content)

        col_img, col_ocr, col_preview = st.columns([1, 1, 1])
        with col_img:
            with st.container(height=st.session_state.ui_config.ocr_result_height, border=True):
                GradingUIComponents._display_question_images(question, student)
        with col_ocr:
            with st.container(height=st.session_state.ui_config.ocr_result_height, border=True):
                edited_text = GradingUIComponents._display_ocr_results(question, student)
        with col_preview:
            with st.container(height=st.session_state.ui_config.ocr_result_height, border=True):
                GradingUIComponents._display_content_preview(edited_text)

        col_answer, col_grade = st.columns([1, 1])
        with col_answer:
            GradingUIComponents._display_standard_answer(question)
        with col_grade:
            GradingUIComponents._display_grading_result(question, student)

    # ------------------------------------------------------------------
    # 题目相关交互
    # ------------------------------------------------------------------
    @staticmethod
    def handle_single_question_operations(
        question: Question,
        student: Dict,
    ) -> Tuple[Optional[str], Optional[Question]]:
        """检测单题识别/阅卷按钮点击，并返回 (操作类型, 目标题目)。"""
        if st.session_state.get(f"single_ocr_request_{question.id}"):
            st.session_state[f"single_ocr_request_{question.id}"] = False
            return "single_ocr", question
        if st.session_state.get(f"single_grade_request_{question.id}"):
            st.session_state[f"single_grade_request_{question.id}"] = False
            return "single_grade", question
        return None, None

    # ------------------------------------------------------------------
    # 其它工具展示
    # ------------------------------------------------------------------
    @staticmethod
    def display_student_and_paper_info(selected_paper: ExamPaper, display_student: Dict):
        st.header(f"试卷: {selected_paper.name}")
        st.info(f"当前显示考生: **{display_student['secret_code']}** ")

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
        if not st.session_state.get("selected_exam_id"):
            return

        exam_id = st.session_state.selected_exam_id

        # 初始化 current_exam_id_for_students，防止 AttributeError
        st.session_state.setdefault("current_exam_id_for_students", None)

        # 当试卷切换时，重新获取学生列表并清空状态
        if (st.session_state.current_exam_id_for_students != exam_id or "current_exam_id_for_students" not in st.session_state):
            
            students = api_client.list_students(exam_id=exam_id)
            st.session_state.students_map = {s['id']: s for s in students}
            st.session_state.secret_code_map = {s['secret_code']: s['id'] for s in students}
            st.session_state.current_exam_id_for_students = exam_id
            st.session_state.pop("selected_student", None)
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
            select_student = st.session_state.get("selected_student")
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
            current_student = st.session_state.get("selected_student")
            
            if not current_student or current_student["id"] != selected_id:
                st.session_state.selected_student = st.session_state.students_map[selected_id]
                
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
    def _display_question_images(question: Question, student: Dict):
        """显示指定题目的所有图片。"""
        from pathlib import Path
        st.write("答题卡图片：")
        
        # 从会话中获取当前题目的图片路径（使用包含学生ID的唯一键）
        image_path_str = st.session_state.get(f"current_image_path_{student['id']}_{question.id}", None)

        # 如果没有，则调用API获取
        if not image_path_str:
            try:
                image_path_str = api_client.assign_image(
                    exam_id=st.session_state.selected_exam_id,
                    student_id=student['id'],
                    question_id=question.id
                )
                st.session_state[f"current_image_path_{student['id']}_{question.id}"] = image_path_str
            except Exception as e:
                st.error(f"加载图片失败: {e}")
                return
            
        if image_path_str:
            try:
                img_path = Path(image_path_str)
                if img_path.is_file():
                    st.image(str(img_path), use_container_width=True)
                else:
                    st.warning(f"图片路径无效或不是文件: {image_path_str}")
            except Exception as e:
                st.error(f"加载图片失败: {e}")
        else:
            st.info("该题目没有关联的图片。")

    @staticmethod
    def _display_ocr_results(question: Question, student: Dict) -> str:
        """显示并允许编辑OCR识别结果，并通过on_change保存。"""
        session_key = SessionManager.get_editable_ocr_text_key(student['id'], question.id)
        pristine_key = f"pristine_{session_key}"
        widget_key = f"ocr_textarea_{student['id']}_{question.id}"

        # 如果session中没有，则从数据库获取初始值
        if session_key not in st.session_state:
            try:
                result = api_client.get_student_single_result(
                    exam_id=st.session_state.selected_exam_id,
                    student_id=student['id'],
                    question_id=question.id
                )
                initial_text = result.get('recognized_text', '')
            except Exception:
                initial_text = ''
            
            # 初始化 "逻辑" 和 "原始" 状态
            st.session_state[session_key] = initial_text
            st.session_state[pristine_key] = initial_text
        
        # 关键修复：在渲染前，始终将控件的状态与逻辑状态同步
        st.session_state[widget_key] = st.session_state.get(session_key, "")

        # st.text_area会自动从它的key中获取和显示值
        st.text_area(
            "识别结果（可编辑）",
            key=widget_key,
            height=st.session_state.ui_config.ocr_result_height,
            on_change=GradingUIComponents._handle_ocr_text_change,
            args=(student['id'], question.id)
        )
        
        # 返回当前显示的值
        return st.session_state.get(widget_key, "")

    @staticmethod
    def _handle_ocr_text_change(student_id: int, question_id: int):
        """当OCR文本框内容改变时调用的回调函数。"""
        session_key = SessionManager.get_editable_ocr_text_key(student_id, question_id)
        pristine_key = f"pristine_{session_key}"
        widget_key = f"ocr_textarea_{student_id}_{question_id}"

        # 关键修复：从组件自身的key中获取最新的值
        current_text = st.session_state.get(widget_key, "")
        original_text = st.session_state.get(pristine_key, "")

        if current_text != original_text:
            try:
                user_id = auth_manager.get_current_user_id()
                api_client.record_ocr(
                    exam_id=st.session_state.selected_exam_id,
                    student_id=student_id,
                    question_id=question_id,
                    text=current_text,
                    user_id=user_id,
                )
                # 更新 "原始" 和 "显示" 状态为当前已保存的文本
                st.session_state[pristine_key] = current_text
                st.session_state[session_key] = current_text
                st.toast(f"题目 {question_id} 的修改已保存！")
                logger.info(f"OCR文本已通过on_change保存: 学生{student_id}, 题目{question_id}")
            except Exception as e:
                logger.error(f"通过 on_change 保存OCR文本失败: {e}", exc_info=True)
                st.error(f"保存失败: {e}")
                # 可选：在这里可以把UI上的值回滚
                # st.session_state[widget_key] = original_text

    @staticmethod
    def _display_content_preview(edited_text: str):
        st.markdown("**内容预览**")
        if edited_text and edited_text.strip():
            st.markdown(edited_text)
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
    def _display_grading_result(question: Question, student: Dict):
        """显示单题的阅卷结果 - 支持对比和编辑"""
        st.markdown("**批阅结果**")

        score_key = SessionManager.get_score_key(student["id"], question.id)
        comment_key = SessionManager.get_comment_key(student["id"], question.id)
        manual_score_key = SessionManager.get_manual_score_key(student["id"], question.id)

        ai_score = st.session_state.get(score_key)
        comment = st.session_state.get(comment_key)
        manual_score = st.session_state.get(manual_score_key)

        with st.container(border=True, height=200):
            # 分数对比行
            col1, col2, col3 = st.columns([1, 1, 2])
            
            with col1:
                st.metric("AI评分", f"{ai_score or 0} / {question.score}")
            
            with col2:
                st.metric("人工评分", f"{manual_score or 0} / {question.score}")
            
            with col3:
                # AI分数编辑
                if ai_score is not None:
                    new_score = st.number_input(
                        "修改AI分数",
                        min_value=0.0,
                        max_value=float(question.score),
                        value=float(ai_score),
                        step=0.5,
                        key=f"score_edit_{student['id']}_{question.id}"
                    )
                    if new_score != ai_score:
                        # 使用record_grade函数保存修改后的分数
                        from utils.auth_manager import auth_manager
                        
                        user_id = auth_manager.get_current_user_id() if auth_manager else None
                        try:
                            api_client.record_grade(
                                exam_id=st.session_state.get("selected_exam_id"),
                                student_id=student["id"],
                                question_id=question.id,
                                score=new_score,
                                grader_comment=comment,
                                user_id=user_id
                            )
                            # 更新session state
                            st.session_state[score_key] = new_score
                            st.success(f"分数已更新为: {new_score}")
                            st.rerun()
                        except Exception as e:
                            st.error(f"分数更新失败: {e}")
            
            # 评语显示
            if comment:
                st.info(f"**AI评语:** {comment}")
            else:
                st.info("无AI评语")