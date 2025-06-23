import streamlit as st
import logging
from pathlib import Path
from PIL import Image
import uuid
import json
import os

import sys
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from core.schemas import ExamPaper, Question
from core.ocr import get_recognizer, RECOGNIZER_MAP
from utils import save_exam_paper

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

st.set_page_config(page_title="试卷与答案录入", layout="wide")

# --- Session State ---
def initialize_session_state():
    keys_to_init = {
        'ocr_text_paper': "",
        'ocr_text_answer': "",
        'questions': [],
        'paper_image': None,
        'answer_image': None
    }
    for key, default_value in keys_to_init.items():
        if key not in st.session_state:
            st.session_state[key] = default_value

# --- Core Logic ---
def perform_ocr(image: Image.Image, mode: str) -> str:
    try:
        recognizer = get_recognizer(mode)
        # This prompt is tailored for recognizing printed text on exam papers
        prompt = """This image contains printed text, likely from an exam paper.
Please recognize all text content, ensuring each line is captured.
The content may include Chinese text, mathematical formulas, numbers, and symbols.
All mathematical content should be returned in LaTeX format for accuracy."""
        result = recognizer.recognize(image, prompt)
        return result or "Unable to extract any text from the image."
    except Exception as e:
        logger.error(f"OCR execution failed: {e}", exc_info=True)
        st.error(f"OCR recognition failed: {e}")
        return "An error occurred with the OCR service."

# --- UI Components ---
def build_sidebar():
    logo_path = project_root / "data" / "a4-3xbblue.png"
    if logo_path.exists(): st.sidebar.image(str(logo_path))
    
    st.sidebar.title("操作面板")
    
    st.sidebar.subheader("1. 配置识别模型")
    ocr_mode = st.sidebar.selectbox(
        "选择OCR识别器模式",
        options=list(RECOGNIZER_MAP.keys()),
        index=0, # Default to "local"
        help="选择用于识别试卷和答案文字的模型实现。"
    )
    
    st.sidebar.subheader("2. 选择试卷图片")
    paper_image_dir = project_root / "input_images" / "paper"
    if not paper_image_dir.exists():
        paper_image_dir.mkdir(parents=True)
    
    # Sort the list of images alphabetically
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
            st.session_state.ocr_text_paper = perform_ocr(st.session_state.paper_image, ocr_mode)

    st.sidebar.subheader("3. 上传答案图片")
    st.sidebar.info("如果标准答案在另一张图片上，请在此处上传。")
    uploaded_answer = st.sidebar.file_uploader("上传答案图片", type=['jpg', 'jpeg', 'png'])
    if uploaded_answer: st.session_state.answer_image = Image.open(uploaded_answer)
    if st.sidebar.button("识别答案文字", disabled=not st.session_state.answer_image, use_container_width=True):
        with st.spinner("正在识别答案..."):
            st.session_state.ocr_text_answer = perform_ocr(st.session_state.answer_image, ocr_mode)

def build_ocr_display():
    if st.session_state.paper_image or st.session_state.answer_image:
        st.subheader("OCR识别结果")
        col1, col2 = st.columns(2)
        with col1:
            if st.session_state.paper_image:
                st.image(st.session_state.paper_image, caption="试卷图片预览", use_container_width=True)
                st.text_area("识别出的题目内容", value=st.session_state.ocr_text_paper, height=300)
        with col2:
            if st.session_state.answer_image:
                st.image(st.session_state.answer_image, caption="答案图片预览", use_container_width=True)
                st.text_area("识别出的答案/解析", value=st.session_state.ocr_text_answer, height=300)

def build_question_editor():
    # Only show editor if there are questions, inside an expander
    expander_expanded = len(st.session_state.questions) > 0
    with st.expander("题目编辑器", expanded=expander_expanded):
        st.markdown("请根据上方OCR识别结果，编辑并完善题目信息。点击下方按钮添加新题目。")
        
        for i, q in enumerate(st.session_state.questions):
            with st.container():
                st.markdown(f"---")
                
                title_col, delete_col = st.columns([0.9, 0.1])
                with title_col:
                    st.markdown(f"**题目 {i+1}**")
                with delete_col:
                    if st.button("🗑️", key=f"delete_{i}", help="删除此题目", use_container_width=True):
                        st.session_state.questions.pop(i)
                        st.rerun()

                content_col, settings_col = st.columns([2, 1])
                with content_col:
                    # Content Area with Fill button
                    c_c1, c_c2 = st.columns([0.85, 0.15])
                    with c_c1:
                        q['content'] = st.text_area("题目内容", value=q['content'], key=f"content_{i}", height=120)
                    with c_c2:
                        st.write(" ") 
                        st.write(" ") 
                        if st.button("⬇️ 填充", key=f"fill_content_{i}", help="从识别出的题目内容填充"):
                            q['content'] = st.session_state.ocr_text_paper
                            st.rerun()
                    
                    # Answer Area with Fill button
                    a_c1, a_c2 = st.columns([0.85, 0.15])
                    with a_c1:
                        q['standard_answer'] = st.text_input("标准答案", value=q['standard_answer'], key=f"answer_{i}")
                    with a_c2:
                        if st.button("⬇️ 填充", key=f"fill_answer_{i}", help="从识别出的答案/解析填充"):
                            q['standard_answer'] = st.session_state.ocr_text_answer
                            st.rerun()

                    q['explanation'] = st.text_area("评分解析（主观题）", value=q['explanation'], key=f"explanation_{i}", height=120)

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
                    coord_cols = st.columns(4)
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

def build_save_form():
    # This form will now also be inside the expander if there are questions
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
                    exam_paper = ExamPaper(id=paper_id, name=paper_name, description=paper_description, total_score=total_score, questions=[Question(**q) for q in st.session_state.questions])
                    file_path = project_root / "data" / f"{paper_id}.json"
                    if save_exam_paper(exam_paper, str(file_path)):
                        st.success(f"试卷模板已成功保存到: `{file_path}`")
                        st.balloons()
                    else:
                        st.error("保存失败，请检查日志。")
                except Exception as e:
                    st.error(f"创建或保存试卷时出错: {e}")

# --- Main Page ---
def main_page():
    st.title("试卷与答案录入")
    st.markdown("欢迎！请从左侧面板开始，通过OCR辅助创建一个新的阅卷模板。")
    build_sidebar()
    build_ocr_display()
    st.markdown("---")
    build_question_editor()
    build_save_form()

if __name__ == "__main__":
    initialize_session_state()
    main_page() 