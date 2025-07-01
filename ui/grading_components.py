from __future__ import annotations

"""智慧阅卷页面专用 UI 组件。
从原 ui_components.py 中抽取与阅卷业务直接相关的方法，
保留纯 UI 逻辑，不涉及核心模型或数据库调用。
"""

import logging
from pathlib import Path
from typing import Dict, Optional, Tuple, List

import streamlit as st

from core.schemas import Question, ExamPaper
from core.ocr import RECOGNIZER_MAP
from core.graders import GRADER_MAP
from utils.session_manager import SessionManager
from utils.image_manager import ImageManager
from utils.text_processor import latex_formatter

from .base_components import BaseUIComponents, UIConfig

logger = logging.getLogger(__name__)


class GradingUIComponents(BaseUIComponents):
    """智慧阅卷相关 UI 组件集合"""

    # ------------------------------------------------------------------
    # 侧边栏
    # ------------------------------------------------------------------
    def create_sidebar(self) -> Tuple[Optional[ExamPaper], Optional[str], Optional[str], bool]:
        """完整侧边栏：环境检查 + 模型配置 + 试卷选择 + 执行按钮"""
        st.sidebar.image(
            str(self.project_root / "data" / "a4-3xbblue.png"),
            use_container_width=self.ui_config.logo_use_container_width,
        )
        st.sidebar.title("操作面板")

        # 环境变量状态
        self._create_env_config_section()

        # 模型配置
        ocr_mode, grader_mode = self._create_model_config_section()

        # 试卷选择
        selected_paper = self._create_paper_selection_section()

        # 操作按钮
        start_recognition = self._create_action_section(selected_paper)

        return selected_paper, ocr_mode, grader_mode, start_recognition

    def create_sidebar_without_action(self) -> Tuple[Optional[ExamPaper], Optional[str], Optional[str]]:
        """不含操作按钮的侧边栏（用于插学生选择器的场景）"""
        st.sidebar.image(
            str(self.project_root / "data" / "a4-3xbblue.png"),
            use_container_width=self.ui_config.logo_use_container_width,
        )
        st.sidebar.title("操作面板")

        # 模型配置
        ocr_mode, grader_mode = self._create_model_config_section()

        # 试卷选择
        selected_paper = self._create_paper_selection_section()

        return selected_paper, ocr_mode, grader_mode

    def create_action_section_only(self, selected_paper: Optional[ExamPaper]) -> bool:
        """仅创建"开始识别"按钮区域"""
        return self._create_action_section(selected_paper)

    # ------------------------------------------------------------------
    # 私有侧边栏片段
    # ------------------------------------------------------------------
    def _create_env_config_section(self):
        """环境变量配置检查"""
        st.sidebar.subheader("环境配置状态")
        with st.sidebar.expander("查看配置详情", expanded=False):
            if st.button("刷新配置", key="refresh_env"):
                st.session_state.env_config_cache_data = None
                self.config_manager.check_env_config(force_reload=True)
                st.rerun()

            env_status, env_values = self.config_manager.check_env_config()
            for key, status in env_status.items():
                status_icon = "✅" if status else "❌"
                display_value = "已配置" if key == "DASHSCOPE_API_KEY" and status else env_values.get(key, "未设置")
                st.write(f"{status_icon} **{key}**: {display_value}")

            if not all(env_status.values()):
                st.warning("⚠️ 部分环境变量未配置，可能影响API功能使用。")
            else:
                st.success("✅ 所有环境变量配置完成！")

    def _create_model_config_section(self) -> Tuple[str, str]:
        """OCR/LLM 模型下拉选择"""
        st.sidebar.subheader("配置模型")

        current_ocr_mode = st.session_state.get("current_ocr_mode")
        current_grader_mode = st.session_state.get("current_grader_mode")

        ocr_mode = st.sidebar.selectbox(
            "选择OCR识别方式",
            list(RECOGNIZER_MAP.keys()),
            index=list(RECOGNIZER_MAP.keys()).index(current_ocr_mode) if current_ocr_mode in RECOGNIZER_MAP else 0,
        )
        grader_mode = st.sidebar.selectbox(
            "选择LLM阅卷方式",
            list(GRADER_MAP.keys()),
            index=list(GRADER_MAP.keys()).index(current_grader_mode) if current_grader_mode in GRADER_MAP else 0,
        )

        SessionManager.update_ocr_mode(ocr_mode)
        SessionManager.update_grader_mode(grader_mode)

        return ocr_mode, grader_mode

    def _create_paper_selection_section(self) -> Optional[ExamPaper]:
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

    def _create_action_section(self, selected_paper: Optional[ExamPaper]) -> bool:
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
    def display_question_ui(self, question: Question, student: Dict):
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
            with st.container(height=self.ui_config.ocr_result_height, border=True):
                self._display_question_images(question, student)
        with col_ocr:
            with st.container(height=self.ui_config.ocr_result_height, border=True):
                edited_text = self._display_ocr_results(question, student)
        with col_preview:
            with st.container(height=self.ui_config.ocr_result_height, border=True):
                self._display_content_preview(edited_text)

        col_answer, col_grade = st.columns([1, 1])
        with col_answer:
            self._display_standard_answer(question)
        with col_grade:
            self._display_grading_result(question, student)

    # ------------------------------------------------------------------
    # 题目相关交互
    # ------------------------------------------------------------------
    def handle_single_question_operations(
        self,
        question: Question,
        student: Dict,
        exam_paper: ExamPaper,
        ocr_mode: str,
        grader_mode: str,
    ) -> Tuple[Optional[str], Optional[Question]]:
        """检测单题识别/阅卷按钮点击"""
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
    def display_student_and_paper_info(self, selected_paper: ExamPaper, display_student: Dict):
        st.header(f"试卷: {selected_paper.name}")
        st.info(f"当前显示考生: **{display_student['secret_code']}** ")

    def check_and_display_batch_grading_button(
        self,
        selected_paper: ExamPaper,
        display_student: Dict,
        sorted_questions: List[Question],
    ) -> bool:
        if any(
            st.session_state.get(SessionManager.get_editable_ocr_text_key(display_student['id'], q.id))
            for q in sorted_questions
        ):
            return self.display_grading_button(selected_paper)
        return False

    def display_sidebar_student_selector(self):
        """学生密号选择器（支持前缀过滤）"""
        if not st.session_state.get("selected_exam_id"):
            return

        exam_id = st.session_state.selected_exam_id

        if (
            "current_exam_id_for_students" not in st.session_state
            or st.session_state.current_exam_id_for_students != exam_id
        ):
            from core.db import list_students

            students = list_students(exam_id)
            st.session_state.students_map = {s['id']: s for s in students}
            st.session_state.secret_code_map = {s['secret_code']: s['id'] for s in students}
            st.session_state.current_exam_id_for_students = exam_id
            st.session_state.pop("selected_student", None)
            SessionManager.clear_grading_states()

        if not st.session_state.get("secret_code_map"):
            st.sidebar.warning("当前试卷下没有找到学生记录。")
            return

        search_input = st.sidebar.text_input(
            "输入学生密号（前缀搜索）",
            value=st.session_state.get("student_search_input", ""),
            key="student_search_input",
            help="可输入密号前几位进行快速过滤，最多显示30条匹配结果。",
        )

        all_codes = list(st.session_state.secret_code_map.keys())
        if search_input:
            suggestions = [c for c in all_codes if c.startswith(search_input)][:30]
        else:
            suggestions = all_codes[:20]

        selected_secret_code: Optional[str] = None
        if suggestions:
            selected_student = st.session_state.get("selected_student")
            current_code = selected_student.get("secret_code") if selected_student else None
            default_index = suggestions.index(current_code) if current_code in suggestions else 0

            selected_secret_code = st.sidebar.selectbox(
                f"匹配密号（{len(suggestions)} 条）" if search_input else "学生密号列表",
                options=suggestions,
                index=default_index,
                key="student_selector",
            )
        else:
            st.sidebar.info("未找到匹配密号。")

        if selected_secret_code:
            selected_id = st.session_state.secret_code_map[selected_secret_code]
            current_selected = st.session_state.get("selected_student")
            if not current_selected or current_selected['id'] != selected_id:
                st.session_state.selected_student = st.session_state.students_map[selected_id]
                logging.getLogger(__name__).info(
                    f"切换到学生: ID={selected_id}, SecretCode={selected_secret_code}"
                )
                SessionManager.load_student_results_to_state(exam_id, selected_id)
                st.rerun()

    def display_grading_button(self, exam_paper: ExamPaper) -> bool:
        st.header("统一阅卷")
        st.info("请在上方逐一确认或修改每道题的OCR识别结果。确认无误后，点击下方按钮开始批量阅卷。")
        return st.button("开始阅卷", use_container_width=True)

    # ------------------------------------------------------------------
    # 内部工具函数（图片 / OCR / 预览 / 标准答案 / 阅卷结果）
    # ------------------------------------------------------------------
    def _display_question_images(self, question: Question, student: Dict):
        st.markdown("**作答图片**")

        assigned_images = ImageManager.assign_images_to_question(
            exam_id=st.session_state.selected_paper_id,
            question_id=question.id,
            student_id=student["id"],
        )

        if assigned_images:
            if question.question_type in ["subjective", "calculation"]:
                st.image(assigned_images[0], width=self.ui_config.subjective_image_max_width)
            else:
                st.image(assigned_images, width=self.ui_config.fill_blank_image_width)
        else:
            st.info("暂无图片")

    def _display_ocr_results(self, question: Question, student: Dict) -> str:
        st.markdown("**识别结果（可编辑）**")

        text_key = SessionManager.get_editable_ocr_text_key(student["id"], question.id)
        current_content = st.session_state.get(text_key, "")

        edited_content = st.text_area(
            "识别内容",
            value=current_content,
            height=200,
            key=f"ocr_edit_{student['id']}_{question.id}",
            help="可直接编辑识别结果，按Ctrl+Enter保存",
            label_visibility="collapsed",
        )

        if edited_content != current_content:
            st.session_state[text_key] = edited_content

        return st.session_state.get(text_key, "")

    def _display_content_preview(self, edited_text: str):
        st.markdown("**内容预览**")
        if edited_text and edited_text.strip():
            st.markdown(edited_text)
        else:
            st.info("暂无内容")

    def _display_standard_answer(self, question: Question):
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

    def _display_grading_result(self, question: Question, student: Dict):
        st.markdown("**批阅结果**")

        score_key = SessionManager.get_score_key(student["id"], question.id)
        comment_key = SessionManager.get_comment_key(student["id"], question.id)

        score = st.session_state.get(score_key)
        comment = st.session_state.get(comment_key)

        with st.container(border=True, height=200):
            if score is not None:
                st.metric("得分", f"{score} / {question.score}")
                if comment:
                    st.info(f"**给分理由:** {comment}")
                else:
                    st.info("无评语。")
            else:
                st.info("待阅卷") 