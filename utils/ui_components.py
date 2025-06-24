"""
UI组件模块
负责Streamlit应用的UI组件和布局功能
"""

import streamlit as st
import logging
from pathlib import Path
from PIL import Image
from typing import Tuple, Optional
from dataclasses import dataclass

from core.schemas import Question, ExamPaper, GradingResult
from core.ocr import get_recognizer, RECOGNIZER_MAP
from core.graders import GRADER_MAP
from utils.config_manager import ConfigManager
from utils.session_manager import SessionManager
from utils.image_manager import ImageManager
from utils import save_exam_paper

logger = logging.getLogger(__name__)

@dataclass
class UIConfig:
    """UI配置类，管理界面布局参数"""
    
    # 文本区域高度配置
    ocr_result_height: int = 350
    question_content_height: int = 120
    explanation_height: int = 120
    ocr_display_height: int = 300
    content_preview_height: int = 350
    
    # 图片显示配置
    fill_blank_image_width: int = 150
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
        """从环境变量或配置文件创建UIConfig实例"""
        import os
        return cls(
            ocr_result_height=int(os.getenv('UI_OCR_RESULT_HEIGHT', 350)),
            question_content_height=int(os.getenv('UI_QUESTION_CONTENT_HEIGHT', 120)),
            explanation_height=int(os.getenv('UI_EXPLANATION_HEIGHT', 120)),
            ocr_display_height=int(os.getenv('UI_OCR_DISPLAY_HEIGHT', 300)),
            content_preview_height=int(os.getenv('UI_CONTENT_PREVIEW_HEIGHT', 350)),
            fill_blank_image_width=int(os.getenv('UI_FILL_BLANK_IMAGE_WIDTH', 150)),
            logo_use_container_width=os.getenv('UI_LOGO_USE_CONTAINER_WIDTH', 'true').lower() == 'true',
            question_editor_content_ratio=float(os.getenv('UI_QUESTION_EDITOR_CONTENT_RATIO', 0.85)),
            question_editor_button_ratio=float(os.getenv('UI_QUESTION_EDITOR_BUTTON_RATIO', 0.15)),
            question_editor_main_ratio=int(os.getenv('UI_QUESTION_EDITOR_MAIN_RATIO', 2)),
            question_editor_settings_ratio=int(os.getenv('UI_QUESTION_EDITOR_SETTINGS_RATIO', 1)),
            title_delete_ratio=float(os.getenv('UI_TITLE_DELETE_RATIO', 0.9)),
            delete_button_ratio=float(os.getenv('UI_DELETE_BUTTON_RATIO', 0.1)),
            coordinate_columns=int(os.getenv('UI_COORDINATE_COLUMNS', 4))
        )

class UIComponents:
    """UI组件类"""
    
    def __init__(self, project_root: Path, ui_config: Optional[UIConfig] = None):
        """
        初始化UI组件
        
        Args:
            project_root: 项目根目录路径
            ui_config: UI配置对象，如果为None则使用默认配置
        """
        self.project_root = project_root
        self.config_manager = ConfigManager(project_root)
        self.ui_config = ui_config or UIConfig.from_env()
    
    def create_sidebar(self) -> Tuple[Optional[ExamPaper], Optional[str], Optional[str], bool]:
        """
        创建智慧阅卷的侧边栏
        
        Returns:
            tuple: (选中的试卷, OCR模式, 阅卷模式, 是否点击识别按钮)
        """
        st.sidebar.image(
            str(self.project_root / "data" / "a4-3xbblue.png"), 
            use_container_width=self.ui_config.logo_use_container_width
        )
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
    
    def create_paper_input_sidebar(self) -> str:
        """
        创建试卷录入的侧边栏
        
        Returns:
            str: 选中的OCR模式
        """
        logo_path = self.project_root / "data" / "a4-3xbblue.png"
        if logo_path.exists():
            st.sidebar.image(str(logo_path), use_container_width=self.ui_config.logo_use_container_width)
        
        st.sidebar.title("操作面板")
        
        # 显示环境配置状态
        self._create_env_config_section()
        
        # 配置模型选择
        ocr_mode = self._create_paper_input_ocr_config_section()
        
        # 图片选择和识别
        self._create_image_selection_section(ocr_mode)
        
        return ocr_mode
    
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
        """创建模型配置部分（智慧阅卷用）"""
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
    
    def _create_paper_input_ocr_config_section(self) -> str:
        """创建OCR配置部分（试卷录入用）"""
        st.sidebar.subheader("1. 配置识别模型")
        
        # 设置模式选择的默认值和状态管理
        current_ocr_mode = st.session_state.get('current_ocr_mode')
        
        ocr_mode = st.sidebar.selectbox(
            "选择OCR识别器模式",
            options=list(RECOGNIZER_MAP.keys()),
            index=list(RECOGNIZER_MAP.keys()).index(current_ocr_mode) if current_ocr_mode and current_ocr_mode in RECOGNIZER_MAP else 0,
            help="选择用于识别试卷和答案文字的模型实现。"
        )
        
        # 更新会话状态
        SessionManager.update_ocr_mode(ocr_mode)
        
        return ocr_mode
    
    def _create_image_selection_section(self, ocr_mode: str):
        """创建图片选择和识别部分（试卷录入用）"""
        # 试卷图片选择
        st.sidebar.subheader("2. 选择试卷图片")
        paper_image_dir = self.project_root / "input_images" / "paper"
        if not paper_image_dir.exists():
            paper_image_dir.mkdir(parents=True)
        
        # 排序图片列表
        paper_images = sorted([f.name for f in paper_image_dir.glob("*") if f.suffix in ['.jpg', '.jpeg', '.png']])
        
        if not paper_images:
            st.sidebar.warning(f"在 `{paper_image_dir}` 目录下未找到试卷图片。请上传至该目录。")
            st.session_state.paper_image = None
        else:
            selected_paper_image = st.sidebar.selectbox("选择一张试卷图片进行处理：", paper_images)
            if selected_paper_image:
                image_path = paper_image_dir / selected_paper_image
                st.session_state.paper_image = Image.open(image_path)

        if st.sidebar.button("识别试卷文字", disabled=not st.session_state.paper_image, use_container_width=True):
            with st.spinner("正在识别试卷..."):
                st.session_state.ocr_text_paper = self._perform_ocr(st.session_state.paper_image, ocr_mode)

        # 答案图片上传
        st.sidebar.subheader("3. 上传答案图片")
        st.sidebar.info("如果标准答案在另一张图片上，请在此处上传。")
        uploaded_answer = st.sidebar.file_uploader("上传答案图片", type=['jpg', 'jpeg', 'png'])
        if uploaded_answer:
            st.session_state.answer_image = Image.open(uploaded_answer)
        
        if st.sidebar.button("识别答案文字", disabled=not st.session_state.answer_image, use_container_width=True):
            with st.spinner("正在识别答案..."):
                st.session_state.ocr_text_answer = self._perform_ocr(st.session_state.answer_image, ocr_mode)
    
    def _perform_ocr(self, image: Image.Image, mode: str) -> str:
        """
        执行OCR识别（试卷录入用）
        
        Args:
            image: 要识别的图像
            mode: OCR模式
            
        Returns:
            str: 识别结果
        """
        try:
            recognizer = get_recognizer(mode)
            # 针对试卷录入优化的提示词
            prompt = """This image contains printed text, likely from an exam paper.
Please recognize all text content, ensuring each line is captured.
The content may include Chinese text, mathematical formulas, numbers, and symbols.
All mathematical content should be returned in LaTeX format for accuracy."""
            result = recognizer.recognize(image, prompt)
            return result or "无法从图像中提取任何文字。"
        except Exception as e:
            logger.error(f"OCR执行失败: {e}", exc_info=True)
            st.error(f"OCR识别失败: {e}")
            return "OCR服务发生错误。"
    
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
    
    def display_ocr_results(self):
        """显示OCR识别结果（试卷录入用）"""
        if st.session_state.paper_image or st.session_state.answer_image:
            st.subheader("OCR识别结果")
            col1, col2 = st.columns(2)
            
            with col1:
                if st.session_state.paper_image:
                    st.image(st.session_state.paper_image, caption="试卷图片预览", use_container_width=True)
                    st.text_area("识别出的题目内容", value=st.session_state.ocr_text_paper, height=self.ui_config.ocr_display_height)
            
            with col2:
                if st.session_state.answer_image:
                    st.image(st.session_state.answer_image, caption="答案图片预览", use_container_width=True)
                    st.text_area("识别出的答案/解析", value=st.session_state.ocr_text_answer, height=self.ui_config.ocr_display_height)
    
    def display_question_editor(self):
        """显示题目编辑器（试卷录入用）"""
        # 只在有题目时显示编辑器，使用扩展器
        expander_expanded = len(st.session_state.questions) > 0
        with st.expander("题目编辑器", expanded=expander_expanded):
            st.markdown("请根据上方OCR识别结果，编辑并完善题目信息。点击下方按钮添加新题目。")
            
            for i, q in enumerate(st.session_state.questions):
                with st.container():
                    st.markdown(f"---")
                    
                    title_col, delete_col = st.columns([self.ui_config.title_delete_ratio, self.ui_config.delete_button_ratio])
                    with title_col:
                        st.markdown(f"**题目 {i+1}**")
                    with delete_col:
                        if st.button("🗑️", key=f"delete_{i}", help="删除此题目", use_container_width=True):
                            st.session_state.questions.pop(i)
                            st.rerun()

                    content_col, settings_col = st.columns([self.ui_config.question_editor_main_ratio, self.ui_config.question_editor_settings_ratio])
                    with content_col:
                        # 内容区域带填充按钮
                        c_c1, c_c2 = st.columns([self.ui_config.question_editor_content_ratio, self.ui_config.question_editor_button_ratio])
                        with c_c1:
                            q['content'] = st.text_area("题目内容", value=q['content'], key=f"content_{i}", height=self.ui_config.question_content_height)
                        with c_c2:
                            st.write(" ") 
                            st.write(" ") 
                            if st.button("⬇️ 填充", key=f"fill_content_{i}", help="从识别出的题目内容填充"):
                                q['content'] = st.session_state.ocr_text_paper
                                st.rerun()
                        
                        # 答案区域带填充按钮
                        a_c1, a_c2 = st.columns([self.ui_config.question_editor_content_ratio, self.ui_config.question_editor_button_ratio])
                        with a_c1:
                            q['standard_answer'] = st.text_input("标准答案", value=q['standard_answer'], key=f"answer_{i}")
                        with a_c2:
                            if st.button("⬇️ 填充", key=f"fill_answer_{i}", help="从识别出的答案/解析填充"):
                                q['standard_answer'] = st.session_state.ocr_text_answer
                                st.rerun()

                        q['explanation'] = st.text_area("评分解析（主观题）", value=q['explanation'], key=f"explanation_{i}", height=self.ui_config.explanation_height)

                    with settings_col:
                        q['score'] = st.number_input("分值", value=float(q['score']), min_value=0.0, step=0.5, key=f"score_{i}")
                        q['question_type'] = st.selectbox(
                            "题目类型", 
                            ["fill_blank", "subjective"], 
                            format_func=lambda x: "填空题" if x == "fill_blank" else "主观题",
                            index=["fill_blank", "subjective"].index(q.get('question_type', 'fill_blank')), 
                            key=f"type_{i}"
                        )
                        q['num_blanks'] = st.number_input("题目空数", value=int(q.get('num_blanks', 1)), min_value=1, step=1, key=f"num_blanks_{i}", help="该题目需要几张独立的图片进行作答。例如，一个填空题有两个空，就填2。")

                    with st.expander("设置答题卡坐标"):
                        st.info("此坐标用于在学生答题卡上定位并裁剪本题的作答区域，是准确阅卷的关键。")
                        coord_cols = st.columns(self.ui_config.coordinate_columns)
                        q['crop_coordinates']['x'] = coord_cols[0].number_input("X", value=q['crop_coordinates']['x'], key=f"x_{i}")
                        q['crop_coordinates']['y'] = coord_cols[1].number_input("Y", value=q['crop_coordinates']['y'], key=f"y_{i}")
                        q['crop_coordinates']['width'] = coord_cols[2].number_input("宽度", value=q['crop_coordinates']['width'], key=f"w_{i}")
                        q['crop_coordinates']['height'] = coord_cols[3].number_input("高度", value=q['crop_coordinates']['height'], key=f"h_{i}")

            if st.button("添加新题目", use_container_width=True):
                new_id = max((q['id'] for q in st.session_state.questions), default=0) + 1
                st.session_state.questions.append({
                    "id": new_id, 
                    "content": "", 
                    "standard_answer": "", 
                    "score": 5.0, 
                    "explanation": "", 
                    "question_type": "fill_blank",
                    "num_blanks": 1,
                    "crop_coordinates": {"x": 100, "y": 150, "width": 200, "height": 80}
                })
                st.rerun()
    
    def display_save_form(self):
        """显示保存表单（试卷录入用）"""
        # 只在有题目时显示表单
        if st.session_state.questions:
            with st.form("save_paper_form"):
                st.subheader("保存试卷模板")
                paper_name = st.text_input("试卷名称*")
                paper_id = st.text_input("试卷ID* (请使用英文或数字)")
                paper_description = st.text_area("试卷描述")
                
                if st.form_submit_button("保存为JSON文件", use_container_width=True):
                    if not paper_name or not paper_id:
                        st.error("试卷名称和试卷ID是必填项。")
                        return
                    
                    try:
                        total_score = sum(q['score'] for q in st.session_state.questions)
                        exam_paper = ExamPaper(
                            id=paper_id, 
                            name=paper_name, 
                            description=paper_description, 
                            total_score=total_score, 
                            questions=[Question(**q) for q in st.session_state.questions]
                        )
                        file_path = self.project_root / "data" / f"{paper_id}.json"
                        
                        if save_exam_paper(exam_paper, str(file_path)):
                            st.success(f"试卷模板已成功保存到: `{file_path}`")
                            st.balloons()
                            logger.info(f"试卷模板保存成功: {paper_name} ({paper_id})")
                        else:
                            st.error("保存失败，请检查日志。")
                            
                    except Exception as e:
                        logger.error(f"创建或保存试卷时出错: {e}", exc_info=True)
                        st.error(f"创建或保存试卷时出错: {e}")
    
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
                # 填空题：显示所有图片（使用配置的宽度）
                for i, img_path in enumerate(assigned_images):
                    st.image(str(img_path), caption=f"填空 {i+1}", width=self.ui_config.fill_blank_image_width)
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
            height=self.ui_config.ocr_result_height,
            label_visibility="collapsed"
        )
        
        return edited_text
    
    def _display_content_preview(self, edited_text: str):
        """显示内容预览"""
        st.markdown("**内容预览**")
        with st.container(height=self.ui_config.content_preview_height, border=True):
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
            
            if grade_info:
                try:
                    res = GradingResult(**grade_info)
                    st.metric("得分", f"{res.score} / {res.max_score}")
                    st.info(f"**给分理由:** {res.rationale}")
                    logger.debug(f"题目 {question.id} 批阅结果显示成功: {res.score}/{res.max_score}")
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

# UI参数配置（可选）：
UI_OCR_RESULT_HEIGHT=350
UI_QUESTION_CONTENT_HEIGHT=120
UI_EXPLANATION_HEIGHT=120
UI_OCR_DISPLAY_HEIGHT=300
UI_CONTENT_PREVIEW_HEIGHT=350
UI_FILL_BLANK_IMAGE_WIDTH=150
UI_LOGO_USE_CONTAINER_WIDTH=true
                """, language="bash") 