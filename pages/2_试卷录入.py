import streamlit as st
import logging
from pathlib import Path
import sys
from dotenv import load_dotenv
from typing import Optional, Tuple
from ui.base_components import BaseUIComponents
from utils.config_manager import ConfigManager
from utils.file_loader import save_exam_paper
from ui.auth_components import AuthUIComponents as AuthUI

# --- 初始化与导入 ---
# 首先加载环境变量
project_root = Path(__file__).parent.parent
load_dotenv(project_root / ".env")

# 将项目根目录添加到Python路径
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from utils.auth_manager import auth_manager
from utils.session_manager import SessionManager
from ui.paper_input_components import PaperInputUIComponents as PaperInputUI
from schemas import ExamPaper
from utils.api_client import api_client

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 初始化全局会话状态（含 ConfigManager）
SessionManager.initialize_base_session_state(project_root)
SessionManager.initialize_paper_input_page_state()

st.set_page_config(page_title="试卷与答案录入", layout="wide")
BaseUIComponents._apply_custom_css()

missing_vars = st.session_state.config_manager.get_missing_vars()
BaseUIComponents.display_env_config_warning(missing_vars)

# 默认 OCR 模式 remote 优先
from core.ocr import RECOGNIZER_MAP
if st.session_state.current_ocr_mode is None:
    preferred = ['remote', 'api', 'local']
    st.session_state.current_ocr_mode = next(
        (m for m in preferred if m in RECOGNIZER_MAP),
        list(RECOGNIZER_MAP.keys())[0] if RECOGNIZER_MAP else 'remote'
    )

def handle_save(form_data: dict):
    """根据表单数据执行保存逻辑：后端API + 本地JSON备份。"""
    paper_name = form_data["paper_name"].strip()
    paper_id = form_data["paper_id"].strip()
    img_root_path = form_data.get("img_root_path", "").strip()

    if not paper_name or not paper_id:
        st.error("试卷名称和试卷ID是必填项。")
        return

    total_score = sum(q.score for q in st.session_state.questions)
    exam_paper = ExamPaper(
        id=paper_id,
        name=paper_name,
        description=form_data["paper_description"],
        total_score=total_score,
        questions=st.session_state.questions,
    )

    api_saved, json_saved = False, False

    # 1. 保存到后端数据库
    try:
        api_client.create_exam(exam_paper, img_root_path)
        logger.info(f"试卷模板已成功通过API保存至数据库 (ID={paper_id})")
        api_saved = True
    except Exception as e:
        st.error(f"保存到数据库失败: {e}")
        logger.error(f"API保存试卷失败: {e}", exc_info=True)

    # 2. 保存到本地JSON文件
    try:
        file_path = project_root / "data" / f"{paper_id}.json"
        if save_exam_paper(exam_paper, str(file_path)):
            json_saved = True
    except Exception as e:
        st.warning(f"保存为JSON文件备份失败: {e}")
        logger.error(f"保存JSON失败: {e}", exc_info=True)

    # 3. 根据结果显示最终信息
    if api_saved and json_saved:
        st.success("试卷已成功保存到数据库，并创建了本地JSON备份！")
    elif api_saved:
        st.success("试卷已成功保存到数据库！")
    elif json_saved:
        st.success("试卷仅成功创建了本地JSON备份！")
    else:
        st.error("所有保存操作均失败，请检查日志。")
        return # 全部失败则终止

    # 4. 成功后刷新状态
    SessionManager.load_available_papers(force_reload=True)
    SessionManager.reset_paper_input_state()
    st.rerun()


def display_paper_input_page():
    """显示试卷录入主页面"""
    # 权限检查
    auth_manager.require_role("teacher")

    # 侧边栏
    ocr_mode, req_paper_ocr, req_answer_ocr = PaperInputUI.create_paper_input_sidebar()
    # 显示用户信息和登出按钮
    AuthUI.show_user_info_topbar()
    if req_paper_ocr and st.session_state.paper_image:
        with st.spinner("正在识别试卷..."):
            try:
                st.session_state.ocr_text_paper = api_client.ocr(
                    st.session_state.paper_image.getvalue(),
                    exam_id="draft", student_id=0, question_id=0,
                    mode=ocr_mode, question_type="subjective",
                )
            except Exception as e:
                st.error(f"OCR识别失败: {e}")

    if req_answer_ocr and st.session_state.answer_image:
        with st.spinner("正在识别答案..."):
            try:
                st.session_state.ocr_text_answer = api_client.ocr(
                    st.session_state.answer_image.getvalue(),
                    exam_id="draft", student_id=0, question_id=1,
                    mode=ocr_mode, question_type="subjective",
                )
            except Exception as e:
                st.error(f"OCR识别失败: {e}")
    
    PaperInputUI.display_exam_ocr_results()
    st.markdown("---")
    PaperInputUI.display_question_editor()
    
    form_data = PaperInputUI.display_save_form()
    if form_data:
        handle_save(form_data)

# --- 主程序入口 ---
display_paper_input_page() 