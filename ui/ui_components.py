"""
UI组件模块 (纯 UI 版本)
仅负责 Streamlit 组件的展示与布局，不直接调用模型或执行业务逻辑。
"""

import streamlit as st
import logging
from pathlib import Path
from PIL import Image
from typing import Tuple, Optional, Dict
from dataclasses import dataclass

from core.schemas import Question, ExamPaper
from core.ocr import RECOGNIZER_MAP
from core.graders import GRADER_MAP
from utils.config_manager import ConfigManager
from utils.session_manager import SessionManager
from utils.image_manager import ImageManager
from utils.text_processor import latex_formatter

logger = logging.getLogger(__name__)


@dataclass
class UIConfig:
    """UI 配置类，管理界面布局参数"""
    # 文本区域高度配置
    ocr_result_height: int = 350
    question_content_height: int = 120
    explanation_height: int = 120
    ocr_display_height: int = 300
    content_preview_height: int = 350

    # 图片显示配置
    fill_blank_image_width: int = 400  # 填空题图片宽度
    subjective_image_max_width: int = 500  # 主观题图片最大宽度
    logo_use_container_width: bool = True

    # 列布局配置
    question_editor_content_ratio: float = 0.85
    question_editor_button_ratio: float = 0.15
    question_editor_main_ratio: int = 2
    question_editor_settings_ratio: int = 1
    title_delete_ratio: float = 0.9
    delete_button_ratio: float = 0.1

    # 坐标输入列数
    coordinate_columns: int = 4

    @classmethod
    def from_env(cls):
        """从环境变量或配置文件创建 UIConfig 实例"""
        import os
        return cls(
            ocr_result_height=int(os.getenv("UI_OCR_RESULT_HEIGHT", 350)),
            question_content_height=int(os.getenv("UI_QUESTION_CONTENT_HEIGHT", 120)),
            explanation_height=int(os.getenv("UI_EXPLANATION_HEIGHT", 120)),
            ocr_display_height=int(os.getenv("UI_OCR_DISPLAY_HEIGHT", 300)),
            content_preview_height=int(os.getenv("UI_CONTENT_PREVIEW_HEIGHT", 350)),
            fill_blank_image_width=int(os.getenv("UI_FILL_BLANK_IMAGE_WIDTH", 400)),
            subjective_image_max_width=int(os.getenv("UI_SUBJECTIVE_IMAGE_MAX_WIDTH", 500)),
            logo_use_container_width=os.getenv("UI_LOGO_USE_CONTAINER_WIDTH", "true").lower() == "true",
            question_editor_content_ratio=float(os.getenv("UI_QUESTION_EDITOR_CONTENT_RATIO", 0.85)),
            question_editor_button_ratio=float(os.getenv("UI_QUESTION_EDITOR_BUTTON_RATIO", 0.15)),
            question_editor_main_ratio=int(os.getenv("UI_QUESTION_EDITOR_MAIN_RATIO", 2)),
            question_editor_settings_ratio=int(os.getenv("UI_QUESTION_EDITOR_SETTINGS_RATIO", 1)),
            title_delete_ratio=float(os.getenv("UI_TITLE_DELETE_RATIO", 0.9)),
            delete_button_ratio=float(os.getenv("UI_DELETE_BUTTON_RATIO", 0.1)),
            coordinate_columns=int(os.getenv("UI_COORDINATE_COLUMNS", 4)),
        )


class UIComponents:
    """纯 UI 组件类（不执行业务逻辑）"""

    def __init__(self, project_root: Path, ui_config: Optional[UIConfig] = None):
        """初始化 UI 组件"""
        self.project_root = project_root
        self.config_manager = ConfigManager(project_root)
        self.ui_config = ui_config or UIConfig.from_env()
        
        # 应用自定义CSS样式
        self._apply_custom_css()

    def _apply_custom_css(self):
        """应用自定义CSS样式"""
        custom_css = """
        <style>
        /* 主色调配置 - 优雅的蓝色系 */
        :root {
            --primary-blue: #0066CC;
            --primary-blue-hover: #0052A3;
            --primary-blue-active: #003E7A;
            --accent-blue: #E6F2FF;
            --text-dark: #1A1A1A;
            --text-medium: #666666;
            --border-light: #E0E0E0;
            --success-green: #00B050;
            --warning-orange: #FF8C00;
        }
        
        /* 多层级选择器确保按钮样式生效 */
        .stButton > button,
        button[kind="primary"],
        button[kind="secondary"],
        .stButton button,
        div[data-testid="stButton"] > button,
        .stFormSubmitButton > button,
        .stForm button[type="submit"] {
            background: linear-gradient(135deg, #0066CC 0%, #0052A3 100%) !important;
            color: white !important;
            border: none !important;
            border-radius: 6px !important;
            font-weight: 500 !important;
            font-size: 14px !important;
            padding: 8px 16px !important;
            transition: all 0.2s ease !important;
            box-shadow: 0 2px 4px rgba(0, 102, 204, 0.2) !important;
        }
        
        .stButton > button:hover,
        button[kind="primary"]:hover,
        button[kind="secondary"]:hover,
        .stButton button:hover,
        div[data-testid="stButton"] > button:hover,
        .stFormSubmitButton > button:hover,
        .stForm button[type="submit"]:hover {
            background: linear-gradient(135deg, #0052A3 0%, #003E7A 100%) !important;
            transform: translateY(-1px) !important;
            box-shadow: 0 4px 8px rgba(0, 102, 204, 0.3) !important;
        }
        
        .stButton > button:active,
        .stButton > button:focus,
        button[kind="primary"]:active,
        button[kind="primary"]:focus,
        button[kind="secondary"]:active,
        button[kind="secondary"]:focus,
        .stButton button:active,
        .stButton button:focus,
        div[data-testid="stButton"] > button:active,
        div[data-testid="stButton"] > button:focus,
        .stFormSubmitButton > button:active,
        .stFormSubmitButton > button:focus,
        .stForm button[type="submit"]:active,
        .stForm button[type="submit"]:focus {
            background: #003E7A !important;
            transform: translateY(0) !important;
            box-shadow: 0 0 0 3px rgba(0, 102, 204, 0.3) !important;
        }
        
        /* 禁用状态的按钮 */
        .stButton > button:disabled,
        button[kind="primary"]:disabled,
        button[kind="secondary"]:disabled,
        .stButton button:disabled,
        div[data-testid="stButton"] > button:disabled,
        .stFormSubmitButton > button:disabled,
        .stForm button[type="submit"]:disabled {
            background: #F0F0F0 !important;
            color: #666666 !important;
            cursor: not-allowed !important;
            transform: none !important;
            box-shadow: none !important;
        }
        
        /* 确保不影响Streamlit系统按钮（右上角的deploy等） */
        .stApp > header button,
        .stApp > .main-header button,
        .stDeployButton button,
        [data-testid="stHeader"] button,
        [data-testid="stToolbar"] button,
        [data-testid="stDecoration"] button,
        .stAppHeader button {
            background: transparent !important;
            color: inherit !important;
            border: inherit !important;
            box-shadow: none !important;
            transform: none !important;
        }
        
        /* 侧边栏样式优化 */
        .css-1d391kg {
            background-color: #FAFBFC;
        }
        
        /* 主容器背景 */
        .stApp {
            background-color: #FFFFFF;
        }
        
        /* 美化成功/警告消息 */
        .stSuccess {
            background-color: rgba(0, 176, 80, 0.1) !important;
            border-left: 4px solid #00B050 !important;
        }
        
        .stWarning {
            background-color: rgba(255, 140, 0, 0.1) !important;
            border-left: 4px solid #FF8C00 !important;
        }
        
        /* 文本区域边框优化 */
        .stTextArea textarea,
        .stTextInput input {
            border: 1px solid #E0E0E0 !important;
            border-radius: 4px !important;
            transition: border-color 0.2s ease !important;
        }
        
        .stTextArea textarea:focus,
        .stTextInput input:focus {
            border-color: #0066CC !important;
            box-shadow: 0 0 0 2px rgba(0, 102, 204, 0.2) !important;
        }
        </style>
        """
        st.markdown(custom_css, unsafe_allow_html=True)

    # ---------------------------------------------------------------------
    # 侧边栏
    # ---------------------------------------------------------------------

    def create_sidebar(self) -> Tuple[Optional[ExamPaper], Optional[str], Optional[str], bool]:
        """创建智慧阅卷页面侧边栏

        Returns:
            (selected_paper, ocr_mode, grader_mode, start_recognition_clicked)
        """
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
        """创建不包含操作部分的侧边栏（用于智慧阅卷，学生选择器会在中间插入）

        Returns:
            (selected_paper, ocr_mode, grader_mode)
        """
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
        """只创建操作部分（用于智慧阅卷，在学生选择器之后调用）

        Returns:
            start_recognition
        """
        return self._create_action_section(selected_paper)

    def create_paper_input_sidebar(self) -> Tuple[str, bool, bool]:
        """创建试卷录入页面侧边栏

        Returns:
            (ocr_mode, request_paper_ocr, request_answer_ocr)
        """
        logo_path = self.project_root / "data" / "a4-3xbblue.png"
        if logo_path.exists():
            st.sidebar.image(str(logo_path), use_container_width=self.ui_config.logo_use_container_width)

        st.sidebar.title("操作面板")

        # OCR 模式选择
        ocr_mode = self._create_paper_input_ocr_config_section()

        # 图片选择与识别按钮
        request_paper_ocr, request_answer_ocr = self._create_image_selection_section()

        return ocr_mode, request_paper_ocr, request_answer_ocr

    # ------------------------------------------------------------------
    # 内部子 UI
    # ------------------------------------------------------------------

    def _create_env_config_section(self):
        """环境配置状态"""
        st.sidebar.subheader("环境配置状态")
        with st.sidebar.expander("查看配置详情", expanded=False):
            if st.button("刷新配置", key="refresh_env"):
                st.session_state.env_config_cache_data = None
                self.config_manager.check_env_config(force_reload=True)
                st.rerun()
            env_status, env_values = self.config_manager.check_env_config()

            for key, status in env_status.items():
                status_icon = "✅" if status else "❌"
                display_value = (
                    "已配置" if key == "DASHSCOPE_API_KEY" and status else env_values.get(key, "未设置")
                )
                st.write(f"{status_icon} **{key}**: {display_value}")

            if not all(env_status.values()):
                st.warning("⚠️ 部分环境变量未配置，可能影响API功能使用。")
            else:
                st.success("✅ 所有环境变量配置完成！")

    def _create_model_config_section(self) -> Tuple[str, str]:
        """模型配置部分（智慧阅卷用）"""
        st.sidebar.subheader("配置模型")

        current_ocr_mode = st.session_state.get("current_ocr_mode")
        current_grader_mode = st.session_state.get("current_grader_mode")

        ocr_mode = st.sidebar.selectbox(
            "选择OCR识别方式",
            list(RECOGNIZER_MAP.keys()),
            index=list(RECOGNIZER_MAP.keys()).index(current_ocr_mode)
            if current_ocr_mode in RECOGNIZER_MAP
            else 0,
        )
        grader_mode = st.sidebar.selectbox(
            "选择LLM阅卷方式",
            list(GRADER_MAP.keys()),
            index=list(GRADER_MAP.keys()).index(current_grader_mode)
            if current_grader_mode in GRADER_MAP
            else 0,
        )

        SessionManager.update_ocr_mode(ocr_mode)
        SessionManager.update_grader_mode(grader_mode)

        return ocr_mode, grader_mode

    def _create_paper_input_ocr_config_section(self) -> str:
        """OCR 配置部分（试卷录入用）"""
        st.sidebar.subheader("1. 配置识别模型")
        current_ocr_mode = st.session_state.get("current_ocr_mode")
        ocr_mode = st.sidebar.selectbox(
            "选择OCR识别器模式",
            options=list(RECOGNIZER_MAP.keys()),
            index=list(RECOGNIZER_MAP.keys()).index(current_ocr_mode)
            if current_ocr_mode in RECOGNIZER_MAP
            else 0,
        )
        SessionManager.update_ocr_mode(ocr_mode)
        return ocr_mode

    def _create_image_selection_section(self) -> Tuple[bool, bool]:
        """图片选择与识别按钮（不执行OCR，返回按钮点击状态）"""
        st.sidebar.subheader("2. 上传试卷图片")
        
        # 上传试卷图片
        uploaded_paper = st.sidebar.file_uploader(
            "选择试卷图片文件", 
            type=["jpg", "jpeg", "png"], 
            key="paper_upload",
            help="上传试卷图片进行OCR识别"
        )
        
        if uploaded_paper:
            # 使用ImageManager预处理图片
            original_image = Image.open(uploaded_paper)
            processed_image = ImageManager.preprocess_image(original_image)
            if processed_image:
                st.session_state.paper_image = processed_image
                st.sidebar.success("试卷图片已上传并预处理完成")
            else:
                st.sidebar.error("图片预处理失败")
                st.session_state.paper_image = None
        else:
            st.session_state.paper_image = None

        request_paper_ocr = st.sidebar.button(
            "识别试卷文字",
            key="btn_paper_ocr",
            disabled=not st.session_state.paper_image,
            use_container_width=True,
        )

        # 答案图片
        st.sidebar.subheader("3. 上传答案图片")
        st.sidebar.info("如果标准答案在另一张图片上，请在此处上传。")
        uploaded_answer = st.sidebar.file_uploader("上传答案图片", type=["jpg", "jpeg", "png"], key="answer_upload")
        if uploaded_answer:
            # 使用ImageManager预处理答案图片
            original_answer_image = Image.open(uploaded_answer)
            processed_answer_image = ImageManager.preprocess_image(original_answer_image)
            if processed_answer_image:
                st.session_state.answer_image = processed_answer_image
            else:
                st.sidebar.error("答案图片预处理失败")
                st.session_state.answer_image = None

        request_answer_ocr = st.sidebar.button(
            "识别答案文字",
            key="btn_answer_ocr",
            disabled=not st.session_state.answer_image,
            use_container_width=True,
        )

        return request_paper_ocr, request_answer_ocr

    def _create_paper_selection_section(self) -> Optional[ExamPaper]:
        """试卷选择部分"""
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
            help="对数据库中所有已扫描但未识别的图片进行OCR识别。"
        )
        return start_recognition

    # ------------------------------------------------------------------
    # 主区域渲染
    # ------------------------------------------------------------------

    def display_question_ui(self, question: Question, student: Dict):
        """单题 UI """
        st.markdown("---")
        
        # 题目标题栏：添加单题操作按钮，调整列比例以对齐
        col_title, col_single_ocr, col_single_grade = st.columns([2.5, 1, 1])
        with col_title:
            st.subheader(f"题目 {question.id} （{question.score}分）")
        with col_single_ocr:
            # 添加空行确保垂直对齐
            st.write("")
            single_ocr_clicked = st.button(
                "识别", 
                key=f"single_ocr_{question.id}",
                use_container_width=True,
                help=f"识别题目{question.id}"
            )
        with col_single_grade:
            st.write("")
            single_grade_clicked = st.button(
                "阅卷", 
                key=f"single_grade_{question.id}",
                use_container_width=True,
                help=f"阅卷题目{question.id}"
            )
        
        # 存储按钮点击状态到session state，供主页面处理
        if single_ocr_clicked:
            st.session_state[f'single_ocr_request_{question.id}'] = True
        if single_grade_clicked:
            st.session_state[f'single_grade_request_{question.id}'] = True
            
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

    def handle_single_question_operations(self, question: Question, student: Dict, exam_paper, ocr_mode: str, grader_mode: str):
        """处理单题操作请求，需要在主页面中配合相应的业务逻辑函数使用"""
        # 检查是否有单题识别请求
        if st.session_state.get(f'single_ocr_request_{question.id}', False):
            st.session_state[f'single_ocr_request_{question.id}'] = False  # 重置标志
            return 'single_ocr', question
        
        # 检查是否有单题阅卷请求  
        if st.session_state.get(f'single_grade_request_{question.id}', False):
            st.session_state[f'single_grade_request_{question.id}'] = False  # 重置标志
            return 'single_grade', question
            
        return None, None

    def display_student_and_paper_info(self, selected_paper, display_student):
        """显示学生和试卷信息"""
        st.header(f"试卷: {selected_paper.name}")
        st.info(f"当前显示考生: **{display_student['secret_code']}** ")

    def check_and_display_batch_grading_button(self, selected_paper, display_student, sorted_questions):
        """检查是否显示批量阅卷按钮并返回点击状态"""
        if any(st.session_state.get(SessionManager.get_editable_ocr_text_key(display_student['id'], q.id)) for q in sorted_questions):
            return self.display_grading_button(selected_paper)
        return False

    def display_sidebar_student_selector(self):
        """在侧边栏显示学生选择器（支持密号前缀实时搜索，避免一次性渲染全部选项）"""
        if not st.session_state.get('selected_exam_id'):
            return

        exam_id = st.session_state.selected_exam_id
        
        # 当试卷切换时，强制刷新学生列表缓存
        if 'current_exam_id_for_students' not in st.session_state or st.session_state.current_exam_id_for_students != exam_id:
            from core.db import list_students
            students = list_students(exam_id)
            # 仅保留必要字段，避免占用过多内存
            st.session_state.students_map = {s['id']: s for s in students}
            st.session_state.secret_code_map = {s['secret_code']: s['id'] for s in students}
            st.session_state.current_exam_id_for_students = exam_id
            # 清空之前选中的学生及其状态，防止跨试卷数据串扰
            st.session_state.pop('selected_student', None)
            SessionManager.clear_grading_states()

        if not st.session_state.get('secret_code_map'):
            st.sidebar.warning("当前试卷下没有找到学生记录。")
            return

        # ---------- 新增：前缀搜索框 ----------
        search_input = st.sidebar.text_input(
            "输入学生密号（前缀搜索）",
            value=st.session_state.get('student_search_input', ''),
            key="student_search_input",
            help="可输入密号前几位进行快速过滤，最多显示30条匹配结果。"
        )
        
        all_codes = list(st.session_state.secret_code_map.keys())
        suggestions: list[str] = []
        if search_input:
            # 过滤前缀匹配，限制返回数量以保证渲染性能
            suggestions = [c for c in all_codes if c.startswith(search_input)][:30]
        else:
            # 输入为空时默认展示前20条
            suggestions = all_codes[:20]
        
        # 给出匹配下拉框（如果有匹配项）
        selected_secret_code: Optional[str] = None
        if suggestions:
            # 计算默认选中项
            selected_student = st.session_state.get('selected_student')
            current_code = selected_student.get('secret_code') if selected_student else None
            default_index = suggestions.index(current_code) if current_code in suggestions else 0

            selected_secret_code = st.sidebar.selectbox(
                f"匹配密号（{len(suggestions)} 条）" if search_input else "学生密号列表",
                options=suggestions,
                index=default_index,
                key="student_selector"
            )
        else:
            st.sidebar.info("未找到匹配密号。")

        # ---------- 处理选择结果 ----------
        if selected_secret_code:
            selected_id = st.session_state.secret_code_map[selected_secret_code]
            current_selected = st.session_state.get('selected_student')
            if not current_selected or current_selected['id'] != selected_id:
                st.session_state.selected_student = st.session_state.students_map[selected_id]
                logging.getLogger(__name__).info(
                    f"切换到学生: ID={selected_id}, SecretCode={selected_secret_code}"
                )
                # 将该学生结果加载到 SessionState
                SessionManager.load_student_results_to_state(exam_id, selected_id)
                st.rerun()

    def display_exam_ocr_results(self):
        """显示 OCR 识别结果（试卷录入）"""
        if st.session_state.paper_image or st.session_state.answer_image:
            st.subheader("OCR识别结果")
            col1, col2 = st.columns(2)
            with col1:
                if st.session_state.paper_image:
                    st.image(
                        st.session_state.paper_image,
                        caption="试卷图片预览",
                        use_container_width=True,
                    )
                    st.text_area(
                        "识别出的题目内容",
                        value=st.session_state.ocr_text_paper,
                        height=self.ui_config.ocr_display_height,
                    )
            with col2:
                if st.session_state.answer_image:
                    st.image(
                        st.session_state.answer_image,
                        caption="答案图片预览",
                        use_container_width=True,
                    )
                    st.text_area(
                        "识别出的答案/解析",
                        value=st.session_state.ocr_text_answer,
                        height=self.ui_config.ocr_display_height,
                    )

    def display_question_editor(self):
        """显示题目编辑器（试卷录入用）"""
        expander_expanded = len(st.session_state.questions) > 0
        with st.expander("题目编辑器", expanded=expander_expanded):
            st.markdown("请根据上方OCR识别结果，编辑并完善题目信息。**重要提醒：请确保题号与实际图片文件名中的数字一致！**")

            for i, q in enumerate(st.session_state.questions):
                with st.container():
                    st.markdown("---")

                    title_col, delete_col = st.columns([
                        self.ui_config.title_delete_ratio,
                        self.ui_config.delete_button_ratio,
                    ])
                    with title_col:
                        st.markdown(f"**题目 {i+1} (题号: {q['id']})**")
                    with delete_col:
                        if st.button("删除", key=f"delete_{i}", help="删除此题目", use_container_width=True):
                            st.session_state.questions.pop(i)
                            st.rerun()

                    content_col, settings_col = st.columns([
                        self.ui_config.question_editor_main_ratio,
                        self.ui_config.question_editor_settings_ratio,
                    ])
                    with content_col:
                        # 内容区域
                        c_c1, c_c2 = st.columns([
                            self.ui_config.question_editor_content_ratio,
                            self.ui_config.question_editor_button_ratio,
                        ])
                        with c_c1:
                            q["content"] = st.text_area(
                                "题目内容",
                                value=q["content"],
                                key=f"content_{i}",
                                height=self.ui_config.question_content_height,
                            )
                        with c_c2:
                            st.write(" ")
                            st.write(" ")
                            if st.button("填充", key=f"fill_content_{i}"):
                                q["content"] = st.session_state.ocr_text_paper
                                st.rerun()

                        # 答案区域
                        a_c1, a_c2 = st.columns([
                            self.ui_config.question_editor_content_ratio,
                            self.ui_config.question_editor_button_ratio,
                        ])
                        with a_c1:
                            q["standard_answer"] = st.text_input(
                                "标准答案", value=q["standard_answer"], key=f"answer_{i}"
                            )
                        with a_c2:
                            if st.button("填充", key=f"fill_answer_{i}"):
                                q["standard_answer"] = st.session_state.ocr_text_answer
                                st.rerun()

                        q["explanation"] = st.text_area(
                            "评分解析（主观题）",
                            value=q["explanation"],
                            key=f"explanation_{i}",
                            height=self.ui_config.explanation_height,
                        )

                    with settings_col:
                        # 题号设置
                        q["id"] = st.number_input(
                            "题号 (必须与图片文件名一致！)",
                            value=int(q["id"]),
                            min_value=1,
                            step=1,
                            key=f"question_id_{i}",
                            help="此题号必须与答题图片文件名中的数字一致，如题号13对应 密号_13.jpg"
                        )
                        q["score"] = st.number_input(
                            "分值",
                            value=float(q["score"]),
                            min_value=0.0,
                            step=0.5,
                            key=f"score_{i}",
                        )
                        q["question_type"] = st.selectbox(
                            "题目类型",
                            ["fill_blank", "subjective"],
                            format_func=lambda x: "填空题" if x == "fill_blank" else "主观题",
                            index=["fill_blank", "subjective"].index(q.get("question_type", "fill_blank")),
                            key=f"type_{i}",
                        )
                        q["num_blanks"] = st.number_input(
                            "题目空数",
                            value=int(q.get("num_blanks", 1)),
                            min_value=1,
                            step=1,
                            key=f"num_blanks_{i}",
                        )

                    with st.expander("设置答题卡坐标"):
                        st.info("此坐标用于在学生答题卡上定位并裁剪本题的作答区域，是准确阅卷的关键。")
                        coord_cols = st.columns(self.ui_config.coordinate_columns)
                        q["crop_coordinates"]["x"] = coord_cols[0].number_input(
                            "X", value=q["crop_coordinates"]["x"], key=f"x_{i}"
                        )
                        q["crop_coordinates"]["y"] = coord_cols[1].number_input(
                            "Y", value=q["crop_coordinates"]["y"], key=f"y_{i}"
                        )
                        q["crop_coordinates"]["width"] = coord_cols[2].number_input(
                            "宽度", value=q["crop_coordinates"]["width"], key=f"w_{i}"
                        )
                        q["crop_coordinates"]["height"] = coord_cols[3].number_input(
                            "高度", value=q["crop_coordinates"]["height"], key=f"h_{i}"
                        )

            # 添加新题目部分
            st.markdown("---")
            st.subheader("添加新题目")
            col1, col2 = st.columns([3, 1])
            
            with col1:
                if "new_question_id" not in st.session_state:
                    # 智能推荐下一个题号
                    existing_ids = [q["id"] for q in st.session_state.questions]
                    suggested_id = max(existing_ids, default=0) + 1
                    st.session_state.new_question_id = suggested_id
                
                new_question_id = st.number_input(
                    "新题目题号 (与图片文件名对应)",
                    value=st.session_state.new_question_id,
                    min_value=1,
                    step=1,
                    key="new_question_id_input",
                    help="例如：题号13将对应图片文件 密号_13.jpg"
                )
                st.session_state.new_question_id = new_question_id
                
            with col2:
                st.write(" ")  # 垂直对齐
                if st.button("添加题目", use_container_width=True):
                    # 检查题号是否已存在
                    existing_ids = [q["id"] for q in st.session_state.questions]
                    if new_question_id in existing_ids:
                        st.error(f"题号 {new_question_id} 已存在，请选择其他题号！")
                    else:
                        st.session_state.questions.append(
                            {
                                "id": new_question_id,
                                "content": "",
                                "standard_answer": "",
                                "score": 5.0,
                                "explanation": "",
                                "question_type": "fill_blank",
                                "num_blanks": 1,
                                "crop_coordinates": {"x": 100, "y": 150, "width": 200, "height": 80},
                            }
                        )
                        # 更新推荐题号
                        st.session_state.new_question_id = new_question_id + 1
                        st.rerun()
            
            # 显示当前题号使用情况
            if st.session_state.questions:
                existing_ids = sorted([q["id"] for q in st.session_state.questions])
                st.info(f"当前已使用的题号: {', '.join(map(str, existing_ids))}")

    def display_grading_button(self, exam_paper: ExamPaper) -> bool:
        """显示阅卷按钮

        Args:
            exam_paper: 当前试卷对象（用于上下文）

        Returns:
            bool: 用户是否点击了"开始阅卷"按钮
        """
        st.header("统一阅卷")
        st.info("请在上方逐一确认或修改每道题的OCR识别结果。确认无误后，点击下方按钮开始批量阅卷。")
        return st.button("开始阅卷", use_container_width=True)

    def display_env_config_warning(self, missing_vars: list):
        """显示环境变量缺失警告"""
        if missing_vars:
            st.error(f"检测到缺少环境变量配置: {', '.join(missing_vars)}")
            st.info("请检查项目根目录的 `.env` 文件，确保所有必要的API密钥和配置都已设置。")
            with st.expander("环境变量配置指南"):
                st.code(
                    """
                        # 在项目根目录的 .env 文件中配置以下变量：

                        DASHSCOPE_API_KEY="your_api_key_here"
                        API_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
                        OCR_MODEL_NAME="nanonets/Nanonets-OCR-s"
                        GRADE_MODEL_NAME="your_grade_model_name"

                        # UI参数配置（可选）：
                        UI_OCR_RESULT_HEIGHT=350
                        UI_QUESTION_CONTENT_HEIGHT=120
                        UI_EXPLANATION_HEIGHT=120
                        UI_OCR_DISPLAY_HEIGHT=300
                        UI_CONTENT_PREVIEW_HEIGHT=350
                        UI_FILL_BLANK_IMAGE_WIDTH=400
                        UI_SUBJECTIVE_IMAGE_MAX_WIDTH=500
                        UI_LOGO_USE_CONTAINER_WIDTH=true
                    """,
                    language="bash",
                )

    # ------------------------------------------------------------------
    # 保存试卷表单（仅展示，业务逻辑交由页面处理）
    # ------------------------------------------------------------------

    def display_save_form(self):
        """展示保存试卷表单"""
        with st.form("save_paper_form"):
            st.subheader("保存试卷模板")
            st.info("点击下方按钮，将把当前编辑的所有题目保存为一套完整的试卷模板。")

            col1, col2 = st.columns(2)
            paper_name = col1.text_input("试卷名称", key="paper_name", placeholder="例如：2024成人高考-高数2")
            paper_id = col2.text_input("试卷ID", key="paper_id", placeholder="例如：Z13GS2")
            
            paper_description = st.text_input("试卷描述（可选）", key="paper_description")
            img_root_path = st.text_input("图片根目录（可选）", key="img_root_path", placeholder="例如: /data/lzx/Z13GS2")

            submitted = st.form_submit_button("保存试卷模板", use_container_width=True)

            if submitted:
                return {
                    "paper_name": paper_name,
                    "paper_id": paper_id,
                    "paper_description": paper_description,
                    "img_root_path": img_root_path,
                }
        return None

    # ------------------------- 私有展示辅助 -------------------------
    def _display_question_images(self, question: Question, student: Dict):
        """显示题目的作答图片"""
        st.markdown("**作答图片**")
        
        assigned_images = ImageManager.assign_images_to_question(
            exam_id=st.session_state.selected_paper_id,
            question_id=question.id,
            student_id=student["id"]
        )

        if assigned_images:
            if question.question_type in ["subjective", "calculation"]:
                # 主观题：不显示caption
                st.image(
                    assigned_images[0], 
                    width=self.ui_config.subjective_image_max_width
                )
            else:
                # 填空题：不显示caption
                st.image(
                    assigned_images,
                    width=self.ui_config.fill_blank_image_width,
                )
        else:
            st.info("暂无图片")

    def _display_ocr_results(self, question: Question, student: Dict) -> str:
        """显示 OCR 识别结果编辑区"""
        st.markdown("**识别结果（可编辑）**")
        
        text_key = SessionManager.get_editable_ocr_text_key(student["id"], question.id)
        current_content = st.session_state.get(text_key, "")
        
        # 使用固定的合理高度，让外层容器处理滚动
        edited_content = st.text_area(
            "识别内容",
            value=current_content,
            height=200,  # 固定高度，简单可靠
            key=f"ocr_edit_{student['id']}_{question.id}",
            help="可直接编辑识别结果，按Ctrl+Enter保存",
            label_visibility="collapsed"
        )
        
        # 当内容发生变化时，更新session state
        if edited_content != current_content:
            st.session_state[text_key] = edited_content
        
        # 返回当前内容用于预览
        return st.session_state.get(text_key, "")

    def _display_content_preview(self, edited_text: str):
        """显示内容预览"""
        st.markdown("**内容预览**")
        
        # 直接显示内容，让外层容器处理滚动
        if edited_text and edited_text.strip():
            st.markdown(edited_text)
        else:
            st.info("暂无内容")

    def _display_standard_answer(self, question: Question):
        """显示标准答案与解析"""
        st.markdown("**标准答案与解析**")
        with st.container(border=True, height=200):
            # 格式化标准答案以正确显示LaTeX
            if question.standard_answer:
                formatted_answer = latex_formatter(
                    question.standard_answer, question.question_type
                )
                st.info(f"**答案:** {formatted_answer}")
            else:
                st.info("**答案:** 未提供")

            if question.explanation:
                st.caption(f"**解析:** {question.explanation}")
            else:
                st.caption("**解析:** 未提供")

    def _display_grading_result(self, question: Question, student: Dict):
        """显示学生特定题目的批阅结果"""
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



    # ... 其余 _display_question_images / _display_ocr_results / _display_content_preview
    # _display_standard_answer / _display_grading_result / display_grading_button
    # display_env_config_warning 方法与旧实现保持一致，已包含在文件上方或保留原实现。

    # ... 后续 _display_question_images / _display_ocr_results / _display_content_preview 等函数原样复制 ... 