import streamlit as st
import logging
from pathlib import Path
import sys
from typing import Dict, List, Tuple, Optional

from dotenv import load_dotenv
from ui.base_components import BaseUIComponents

# 首先加载环境变量
project_root = Path(__file__).parent.parent  # 修正为项目根目录
load_dotenv(project_root / ".env")

# 导入认证管理器并检查用户权限
sys.path.insert(0, str(project_root))
from services.auth_service import auth_manager

# 检查用户认证，要求用户必须登录
auth_manager.require_authentication()

# 将项目根目录添加到Python路径
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from services.api_client import api_client
from schemas import ExamPaper, Question
from services.session_service import SessionManager
from ui.grading_components import GradingUIComponents as GradingUI
from ui.auth_components import AuthUIComponents as AuthUI

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 页面配置
st.set_page_config(
    page_title="阅卷审核", 
    layout="wide", 
    page_icon="📝",
    initial_sidebar_state="expanded")

# 添加CSS隐藏主页面的标题
st.html("""
<style>
/* 隐藏主页面标题 */
.main h1:first-child {
    display: none !important;
}
</style>
""")

# 初始化全局会话状态（含 ConfigManager）
SessionManager.initialize_base_session_state(project_root)
SessionManager.initialize_grading_page_state(project_root)

# 样式与环境检查
BaseUIComponents._apply_custom_css()
missing_vars = st.session_state.config_manager.get_missing_vars()
BaseUIComponents.display_env_config_warning(missing_vars)

# -------- 可用模式（通过API获取并缓存） --------
available_modes = SessionManager.get_available_modes()
ocr_modes = available_modes.get("ocr_modes", [])
grader_modes = available_modes.get("grader_modes", [])

# -------- 默认 OCR / Grader 模式（remote 优先） --------
if st.session_state.current_ocr_mode is None:
    preferred = ['remote', 'api', 'local']
    st.session_state.current_ocr_mode = next(
        (m for m in preferred if m in ocr_modes),
        ocr_modes[0] if ocr_modes else 'remote'
    )

if st.session_state.current_grader_mode is None:
    st.session_state.current_grader_mode = (
        grader_modes[0] if grader_modes else None
    )

def get_or_select_display_student(selected_paper: ExamPaper) -> Optional[Dict]:
    """
    安全地获取当前选中的学生。
    """
    if not selected_paper:
        return None
    selected_student = SessionManager.get_current_student()
    if selected_student and st.session_state.get("current_exam_id_for_students") == selected_paper.id:
        students_map = st.session_state.get("students_map", {})
        if selected_student.get("id") in students_map:
            return selected_student
    return None

def display_grading_page_with_tabs():
    """
    使用Tabs分离两种阅卷模式的主页面渲染逻辑
    """
    # --- 统一的侧边栏 ---
    # 1. 先创建包含通用选项（模型、试卷）的侧边栏
    selected_paper, ocr_mode, grader_mode = GradingUI.create_sidebar_without_action()
    
    # 2. 创建Tabs
    tab_student, tab_question = st.tabs(["按学生阅卷", "按题目阅卷"])

    with tab_student:
        # 3. 在侧边栏动态添加“按学生”模式专属的组件
        if selected_paper:
            GradingUI.display_sidebar_student_selector()
        start_recognition = GradingUI.create_action_section_only(selected_paper)

        # 渲染主内容区域
        if selected_paper:
            display_student = get_or_select_display_student(selected_paper)
            AuthUI.show_unified_user_info_bar()
            if display_student:
                GradingUI.display_student_and_paper_info(selected_paper, display_student)
                if start_recognition:
                    GradingUI.handle_batch_ocr(selected_paper, display_student, ocr_mode, auth_manager.get_current_user_id())
                
                sorted_questions = sorted(selected_paper.questions, key=lambda q: q.id)
                for question in sorted_questions:
                    GradingUI.display_question_ui(question, display_student, selected_paper, grader_mode, auth_manager.get_current_user_id())
                    GradingUI.handle_single_question_operations(
                        question, display_student, selected_paper, ocr_mode, grader_mode, auth_manager.get_current_user_id()
                    )
                
                if GradingUI.check_and_display_batch_grading_button(selected_paper, display_student, sorted_questions):
                    GradingUI.handle_batch_grading(selected_paper, display_student, grader_mode, auth_manager.get_current_user_id())
            else:
                st.info("请在左侧操作面板选择一份试卷以开始。")

    with tab_question:
        # “按题目阅卷”模式现在完全由一个函数在主区域处理
        AuthUI.show_unified_user_info_bar()
        if selected_paper:
            GradingUI.display_full_question_grading_view(
                selected_paper, ocr_mode, grader_mode
            )
        else:
            st.info("请在左侧选择一份试卷以开始。")


# --- Main execution ---
display_grading_page_with_tabs() 