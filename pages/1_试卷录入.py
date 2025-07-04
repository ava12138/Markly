import streamlit as st
import logging
from pathlib import Path
import sys
from dotenv import load_dotenv

# 首先加载环境变量
project_root = Path(__file__).parent.parent
load_dotenv(project_root / ".env")

# 将项目根目录添加到Python路径
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from utils.config_manager import ConfigManager
from utils.session_manager import SessionManager
from ui import PaperInputUIComponents as UIComponents
from utils import save_exam_paper as save_json_file
from core.db import save_exam_paper as save_paper_db, scan_and_insert_images
from core.schemas import ExamPaper, Question
from utils.backend_client import ocr

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def handle_save(form_data: dict):
    """根据表单数据执行保存逻辑"""
    paper_name = form_data["paper_name"].strip()
    paper_id = form_data["paper_id"].strip()
    img_root_path = form_data.get("img_root_path", "").strip()

    if not paper_name or not paper_id:
        st.error("试卷名称和试卷ID是必填项。")
        return

    total_score = sum(q["score"] for q in st.session_state.questions)
    exam_paper = ExamPaper(
        id=paper_id,
        name=paper_name,
        description=form_data["paper_description"],
        total_score=total_score,
        questions=[Question(**q) for q in st.session_state.questions],
    )

    json_saved, db_saved = False, False

    try:
        file_path = project_root / "data" / f"{paper_id}.json"
        if save_json_file(exam_paper, str(file_path)):
            logger.info(f"试卷模板已成功保存到JSON: `{file_path}`")
            json_saved = True
    except Exception as e:
        st.warning(f"保存为JSON文件失败: {e}")
        logger.error(f"保存JSON失败: {e}", exc_info=True)

    try:
        save_paper_db(exam_paper, img_root_path=img_root_path)
        logger.info(f"试卷模板已保存到数据库 (ID={paper_id})")
        db_saved = True
    except Exception as e:
        st.error(f"保存到数据库失败: {e}")
        logger.error(f"保存到数据库失败: {e}", exc_info=True)

    if json_saved and db_saved:
        st.success(f"试卷模板已成功保存到数据库和JSON文件备份！ (ID={paper_id})")
    elif db_saved:
        st.success(f"试卷模板已成功保存到数据库！ (ID={paper_id})")
    elif json_saved:
        st.success(f"试卷模板已成功保存为JSON文件！")
    else:
        st.error("所有保存操作均失败，请检查日志。")
        return

    if db_saved and img_root_path and Path(img_root_path).is_dir():
        with st.spinner(f"正在扫描并录入图片路径: {img_root_path}..."):
            try:
                scan_and_insert_images(paper_id, img_root_path)
                st.success("图片路径录入完成！")
            except Exception as e:
                st.warning(f"图片路径录入失败: {e}")
                logger.warning(f"图片路径录入失败: {e}")
    
    SessionManager.initialize_unified_session_state(project_root)

def display_paper_input_page():
    """显示试卷录入主页面"""
    st.set_page_config(page_title="试卷与答案录入", layout="wide")
    st.title("试卷与答案录入")
    st.markdown("欢迎！请从左侧面板开始，通过OCR辅助创建一个新的阅卷模板。")
    
    config_manager = ConfigManager(project_root)
    ui_components = UIComponents(project_root)

    missing_vars = config_manager.get_missing_vars()
    if missing_vars:
        ui_components.display_env_config_warning(missing_vars)
    
    SessionManager.initialize_unified_session_state(project_root)
    
    ocr_mode, req_paper_ocr, req_answer_ocr = ui_components.create_paper_input_sidebar()
    
    if req_paper_ocr and st.session_state.paper_image:
        with st.spinner("正在识别试卷..."):
            try:
                st.session_state.ocr_text_paper = ocr(
                    st.session_state.paper_image.tobytes(),
                    exam_id="draft",
                    student_id=0,
                    question_id=0,
                    mode=ocr_mode,
                    question_type="subjective",
                )
            except Exception as e:
                st.error(f"OCR识别失败: {e}")

    if req_answer_ocr and st.session_state.answer_image:
        with st.spinner("正在识别答案..."):
            try:
                st.session_state.ocr_text_answer = ocr(
                    st.session_state.answer_image.tobytes(),
                    exam_id="draft",
                    student_id=0,
                    question_id=1,
                    mode=ocr_mode,
                    question_type="subjective",
                )
            except Exception as e:
                st.error(f"OCR识别失败: {e}")
    
    ui_components.display_exam_ocr_results()
    st.markdown("---")
    ui_components.display_question_editor()
    
    form_data = ui_components.display_save_form()
    if form_data:
        handle_save(form_data)

# --- Main execution ---
display_paper_input_page() 