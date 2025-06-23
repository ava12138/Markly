"""
UI组件模块
负责Streamlit应用的UI组件和布局功能
"""

import streamlit as st
import logging
from pathlib import Path
from typing import Tuple, Optional

from core.schemas import Question, ExamPaper, GradingResult
from core.ocr import RECOGNIZER_MAP
from core.graders import GRADER_MAP
from utils.config_manager import ConfigManager
from utils.session_manager import SessionManager
from utils.image_manager import ImageManager

logger = logging.getLogger(__name__)

class UIComponents:
    """UI组件类"""
    
    def __init__(self, project_root: Path):
        """
        初始化UI组件
        
        Args:
            project_root: 项目根目录路径
        """
        self.project_root = project_root
        self.config_manager = ConfigManager(project_root)
    
    def create_sidebar(self) -> Tuple[Optional[ExamPaper], Optional[str], Optional[str], bool]:
        """
        创建侧边栏
        
        Returns:
            tuple: (选中的试卷, OCR模式, 阅卷模式, 是否点击识别按钮)
        """
        st.sidebar.image(str(self.project_root / "data" / "a4-3xbblue.png"), use_container_width=True)
        st.sidebar.title("操作面板")
        
        # 显示环境变量配置状态
        self._create_env_config_section()
        
        # 配置模型选择
        ocr_mode, grader_mode = self._create_model_config_section()
        
        # 试卷选择
        selected_paper = self._create_paper_selection_section()
        
        # 执行操作
        start_recognition = self._create_action_section(selected_paper, ocr_mode)
        
        return selected_paper, ocr_mode, grader_mode, start_recognition
    
    def _create_env_config_section(self):
        """创建环境配置状态部分"""
        st.sidebar.subheader("环境配置状态")
        with st.sidebar.expander("🔧 查看配置详情", expanded=False):
            # 添加刷新按钮
            if st.button("🔄 刷新配置", key="refresh_env"):
                # 清空缓存并强制重新加载
                st.session_state.env_config_cache_data = None
                env_status, env_values = self.config_manager.check_env_config(force_reload=True)
                st.rerun()
            else:
                env_status, env_values = self.config_manager.check_env_config()
            
            for key, status in env_status.items():
                status_icon = "✅" if status else "❌"
                if key == "DASHSCOPE_API_KEY":
                    display_value = "已配置" if status else "未配置"
                else:
                    display_value = env_values.get(key, "未设置") if status else "未设置"
                st.write(f"{status_icon} **{key}**: {display_value}")
            
            if not all(env_status.values()):
                st.warning("⚠️ 部分环境变量未配置，可能影响API功能使用。")
            else:
                st.success("✅ 所有环境变量配置完成！")
    
    def _create_model_config_section(self) -> Tuple[str, str]:
        """创建模型配置部分"""
        st.sidebar.subheader("配置模型")
        
        # 设置模式选择的默认值和状态管理
        current_ocr_mode = st.session_state.get('current_ocr_mode')
        current_grader_mode = st.session_state.get('current_grader_mode')
        
        ocr_mode = st.sidebar.selectbox(
            "选择OCR识别方式", 
            list(RECOGNIZER_MAP.keys()),
            index=list(RECOGNIZER_MAP.keys()).index(current_ocr_mode) if current_ocr_mode and current_ocr_mode in RECOGNIZER_MAP else 0
        )
        grader_mode = st.sidebar.selectbox(
            "选择LLM阅卷方式", 
            list(GRADER_MAP.keys()),
            index=list(GRADER_MAP.keys()).index(current_grader_mode) if current_grader_mode and current_grader_mode in GRADER_MAP else 0
        )
        
        # 更新会话状态
        SessionManager.update_ocr_mode(ocr_mode)
        SessionManager.update_grader_mode(grader_mode)
        
        return ocr_mode, grader_mode
    
    def _create_paper_selection_section(self) -> Optional[ExamPaper]:
        """创建试卷选择部分"""
        st.sidebar.subheader("选择试卷")
        if not st.session_state.exam_papers:
            st.sidebar.warning("`data` 目录无试卷模板，请先创建。")
            return None

        paper_options = {pid: p.name for pid, p in st.session_state.exam_papers.items()}
        selected_paper_id = st.sidebar.selectbox(
            "选择试卷模板",
            options=list(paper_options.keys()),
            format_func=lambda pid: f"{paper_options[pid]} ({pid})",
            key='paper_selector'
        )

        # 更新选中的试卷
        SessionManager.update_selected_paper(selected_paper_id)
        
        return st.session_state.exam_papers.get(selected_paper_id)
    
    def _create_action_section(self, selected_paper: Optional[ExamPaper], ocr_mode: str) -> bool:
        """
        创建执行操作部分
        
        Returns:
            bool: 是否点击了开始识别按钮
        """
        st.sidebar.subheader("执行操作")
        answer_dir = self.project_root / "input_images" / "answer"
        st.sidebar.info(f"将从此目录读取作答图片:\n`{answer_dir}`")
        
        return st.sidebar.button("开始识别", type="primary", use_container_width=True)
    
    def display_question_ui(self, question: Question):
        """
        显示单个题目的UI
        
        Args:
            question: 题目对象
        """
        st.markdown("---")
        state = SessionManager.get_question_state(question.id)
        
        # === 第一行：题目标题（作为核心标识） ===
        st.subheader(f"📝 题目 {question.id} （{question.score}分）")
        with st.container(border=True):
            st.markdown(question.content)
        
        # === 第二行：图片 + 识别结果 + 内容预览 ===
        col_img, col_ocr, col_preview = st.columns([1, 1, 1])
        
        # 左侧：作答图片
        with col_img:
            self._display_question_images(question, state)
        
        # 中间：可编辑的识别结果
        with col_ocr:
            edited_text = self._display_ocr_results(question)
        
        # 右侧：内容预览（LaTeX渲染）
        with col_preview:
            self._display_content_preview(edited_text)
        
        # === 第三行：答案解析 + 批阅结果 ===
        col_answer, col_grade = st.columns([1, 1])
        
        # 左侧：标准答案与解析
        with col_answer:
            self._display_standard_answer(question)
        
        # 右侧：批阅结果
        with col_grade:
            self._display_grading_result(question, state)
    
    def _display_question_images(self, question: Question, state: dict):
        """显示题目的作答图片"""
        st.markdown("**作答图片**")
        
        # 获取已分配的图片（如果已识别）
        assigned_images = state.get("assigned_images", [])
        
        # 如果没有已分配的图片，尝试从answer目录获取图片
        if not assigned_images:
            answer_dir = self.project_root / "input_images" / "answer"
            if answer_dir.exists():
                all_image_files = ImageManager.get_image_files(answer_dir)
                if all_image_files and st.session_state.get('selected_paper_id'):
                    exam_paper = st.session_state.exam_papers[st.session_state.selected_paper_id]
                    assigned_images = ImageManager.assign_images_to_question(
                        question.id, exam_paper, all_image_files
                    )
        
        # 显示图片
        if assigned_images:
            # 根据问题类型使用不同的图片布局
            if question.question_type in ['subjective', 'calculation']:
                # 主观题：显示第一张图片
                st.image(str(assigned_images[0]), caption=f"主观题作答", use_container_width=True)
            else:
                # 填空题：显示所有图片（较小尺寸）
                for i, img_path in enumerate(assigned_images):
                    st.image(str(img_path), caption=f"填空 {i+1}", width=150)
        else:
            st.info("暂无图片")
    
    def _display_ocr_results(self, question: Question) -> str:
        """显示OCR识别结果编辑区"""
        st.markdown("**识别结果（可编辑）**")
        # Get the recognized text from session state
        text_key = f"edited_text_{question.id}"
        
        # 确保session state中有初始值
        if text_key not in st.session_state:
            st.session_state[text_key] = ""
        
        # The text_area now consistently reflects the session state.
        # Its own return value is used for the preview below.
        edited_text = st.text_area(
            "识别结果",
            key=text_key,
            height=200,
            label_visibility="collapsed"
        )
        
        return edited_text
    
    def _display_content_preview(self, edited_text: str):
        """显示内容预览"""
        st.markdown("**内容预览**")
        with st.container(height=200, border=True):
            # Always display the text from the text area above
            st.markdown(edited_text)
    
    def _display_standard_answer(self, question: Question):
        """显示标准答案与解析"""
        st.markdown("**标准答案与解析**")
        with st.container(border=True):
            st.info(f"**答案:** {question.standard_answer}")
            if question.explanation:
                st.caption(f"**解析:** {question.explanation}")
    
    def _display_grading_result(self, question: Question, state: dict):
        """显示批阅结果"""
        st.markdown("**批阅结果**")
        with st.container(border=True):
            grade_info = state.get("grade_info")
            # 添加调试信息
            logger.debug(f"题目 {question.id} 的 grade_info: {grade_info}")
            logger.debug(f"题目 {question.id} 的完整 state: {state}")
            
            if grade_info:
                try:
                    res = GradingResult(**grade_info)
                    st.metric("得分", f"{res.score} / {res.max_score}")
                    st.info(f"**给分理由:** {res.rationale}")
                    logger.info(f"题目 {question.id} 批阅结果显示成功: {res.score}/{res.max_score}")
                except Exception as e:
                    logger.error(f"题目 {question.id} 批阅结果解析失败: {e}")
                    st.error(f"批阅结果格式错误: {e}")
            else:
                st.info("待阅卷")
                logger.debug(f"题目 {question.id} 无批阅结果，状态为待阅卷")
    
    def display_grading_button(self, exam_paper: ExamPaper) -> bool:
        """
        显示阅卷按钮
        
        Args:
            exam_paper: 试卷对象
            
        Returns:
            bool: 是否点击了阅卷按钮
        """
        st.header("统一阅卷")
        st.info("请在上方逐一确认或修改每道题的OCR识别结果。确认无误后，点击下方按钮开始批量阅卷。")
        return st.button("开始阅卷", type="primary", use_container_width=True)
    
    def display_env_config_warning(self, missing_vars: list):
        """
        显示环境配置警告
        
        Args:
            missing_vars: 缺失的环境变量列表
        """
        if missing_vars:
            st.error(f"⚠️ 检测到缺少环境变量配置: {', '.join(missing_vars)}")
            st.info("请检查项目根目录的 `.env` 文件，确保所有必要的API密钥和配置都已设置。")
            with st.expander("🔧 环境变量配置指南"):
                st.code("""
# 在项目根目录的 .env 文件中配置以下变量：

DASHSCOPE_API_KEY="your_api_key_here"
API_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
OCR_MODEL_NAME="nanonets/Nanonets-OCR-s"
GRADE_MODEL_NAME="your_grade_model_name"
                """, language="bash") 