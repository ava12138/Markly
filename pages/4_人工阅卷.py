import streamlit as st
import logging
from pathlib import Path
import sys
from typing import Dict, List, Tuple, Optional

from dotenv import load_dotenv
from ui.base_components import BaseUIComponents

# 首先加载环境变量
project_root = Path(__file__).parent.parent
load_dotenv(project_root / ".env")

# 导入认证管理器并检查用户权限
sys.path.insert(0, str(project_root))
from services.auth_service import auth_manager

# 检查用户认证，要求用户必须登录
auth_manager.require_authentication()

# 将项目根目录添加到Python路径
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from schemas import ExamPaper
from services.session_service import SessionManager
from ui.global_components import GlobalUIComponents

# 确保最新的 GradingUIComponents 方法加载
import importlib
import ui.grading_components as grading_components_module
importlib.reload(grading_components_module)
from ui.grading_components import GradingUIComponents as GradingUI
from ui.auth_components import AuthUIComponents as AuthUI

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

st.set_page_config(
    page_title="人工阅卷 - 按题目",
    page_icon="✍️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 添加CSS隐藏主页面的标题
st.html("""
<style>
/* 隐藏主页面标题 */
.main h1:first-child {
    display: none !important;
}
</style>
""")

# 初始化全局会话状态
SessionManager.initialize_base_session_state(project_root)
SessionManager.initialize_grading_page_state(project_root)

# 样式与环境检查
BaseUIComponents._apply_custom_css()
missing_vars = st.session_state.config_manager.get_missing_vars()
BaseUIComponents.display_env_config_warning(missing_vars)

# -------- 可用模式 --------
available_modes = SessionManager.get_available_modes()
ocr_modes = available_modes.get("ocr_modes", [])
grader_modes = available_modes.get("grader_modes", [])

# -------- 默认 OCR / Grader 模式 --------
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

def get_selected_paper(exam_id: str) -> Optional[ExamPaper]:
    """通过ID查找试卷对象"""
    if not exam_id or not st.session_state.exam_papers:
        return None
    return st.session_state.exam_papers.get(exam_id)

def display_grade_by_question_page():
    """
    渲染"按题目阅卷"模式的页面
    """
    st.title("人工阅卷 - 按题目")
    
    # --- 主内容区 ---
    AuthUI.show_unified_user_info_bar()
    
    # 1. 使用顶部的全局试卷选择器
    exams_list = st.session_state.get('all_exams_list', [])
    selected_exam_id = GlobalUIComponents.create_global_exam_selector(
        exams=exams_list,
        label="请选择需要阅卷的试卷：",
        key="manual_grading_paper_selector"
    )

    SessionManager.update_selected_paper(selected_exam_id)
    
    selected_paper = get_selected_paper(selected_exam_id)
    
    # 2. 分数筛选功能
    score_filter = None
    text_filter = None
    if selected_paper:
        st.markdown("---")
        score_filter = st.number_input(
            "按分数筛选（留空显示所有）",
            min_value=0.0,
            max_value=100.0,
            value=None,
            step=0.5,
            key="score_filter_input",
            help="输入分数显示该题目得此分数的学生，留空显示所有学生"
        )
        # 新增：识别文本模糊筛选
        text_filter_input = st.text_input(
            "按识别文本模糊筛选（留空显示所有）",
            value="",
            key="text_filter_input",
            help="输入关键字进行模糊匹配（不区分大小写），例如：公式、答案片段等"
        )
        text_filter = text_filter_input.strip() if text_filter_input else None
    
    # 3. 从会话状态中获取模型配置
    ocr_mode = st.session_state.current_ocr_mode
    grader_mode = st.session_state.current_grader_mode
    
    if selected_paper:
        # 将筛选参数传递给UI组件
        if hasattr(st.session_state, 'grading_by_question_mode'):
            st.session_state.grading_by_question_mode["score_filter"] = score_filter
            st.session_state.grading_by_question_mode["text_filter"] = text_filter
        
        if hasattr(GradingUI, "display_manual_grading_sidebar"):
            GradingUI.display_manual_grading_sidebar()
        else:
            logger.warning("GradingUI.display_manual_grading_sidebar 未找到，已跳过侧边栏清理控件。")
        
        GradingUI.display_question_grading_ui(
            selected_paper,
            ocr_mode,
            grader_mode,
            key_prefix="question_mode"
        )
    else:
        st.info("请在上方选择一份试卷以开始。")

# --- Main execution ---
display_grade_by_question_page()
