import streamlit as st
import logging
from pathlib import Path
from PIL import Image
from typing import List, Dict, Any
import json
import time
import os

import sys
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from core.schemas import ExamPaper, Question, GradingResult
from core.ocr import get_recognizer, RECOGNIZER_MAP
from core.graders import get_grader, GRADER_MAP
from core.prompts import OcrPrompts
from utils import load_exam_paper
from utils.text_processing import add_latex_delimiters

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

st.set_page_config(page_title="智慧阅卷", layout="wide")

# --- Session State Management ---
def initialize_session_state():
    if 'exam_papers' not in st.session_state:
        st.session_state.exam_papers = load_available_papers(project_root / "data")
    if 'selected_paper_id' not in st.session_state:
        st.session_state.selected_paper_id = None
    if 'grading_states' not in st.session_state:
        st.session_state.grading_states = {}

def get_question_state(question_id: int) -> Dict[str, Any]:
    """获取与特定问题ID关联的状态字典。"""
    if question_id not in st.session_state.grading_states:
        st.session_state.grading_states[question_id] = {
            "assigned_images": [],
            "grade_info": None,
            "error": None
        }
        # 将每个问题的可编辑文本初始化到 session_state 中
        st.session_state[f"edited_text_{question_id}"] = ""
    return st.session_state.grading_states[question_id]

# --- Core Logic ---
def load_available_papers(directory: Path) -> Dict[str, ExamPaper]:
    papers = {}
    if directory.exists():
        sorted_files = sorted(directory.glob("*.json"), key=lambda f: f.name)
        for paper_file in sorted_files:
            paper = load_exam_paper(str(paper_file))
            if paper: papers[paper.id] = paper
    return papers

def run_batch_grading(exam_paper: ExamPaper, grader_mode: str):
    grader = get_grader(mode=grader_mode)
    questions_to_grade = []
    student_answers = []

    for q in exam_paper.questions:
        final_text = st.session_state.get(f"edited_text_{q.id}")
        if final_text is not None:
            questions_to_grade.append(q)
            student_answers.append(final_text)

    if not questions_to_grade:
        st.warning("没有可供阅卷的题目（请确保已完成识别）。")
        return

    progress_bar = st.progress(0, text="准备开始阅卷...")
    
    def progress_callback(percentage, text):
        progress_bar.progress(percentage, text=text)

    try:
        grading_results = grader.grade_batch(
            questions_to_grade, 
            student_answers,
            on_progress=progress_callback
        )
        
        results_to_save = []
        for result in grading_results:
            q_info = next((q for q in exam_paper.questions if q.id == result.question_id), None)
            results_to_save.append({
                "question_id": result.question_id,
                "question_content": q_info.content if q_info else "N/A",
                "student_answer": result.student_answer,
                "score": result.score,
                "max_score": result.max_score,
                "rationale": result.rationale
            })
            state = get_question_state(result.question_id)
            state['grade_info'] = result.model_dump()

        results_dir = project_root / "results"
        results_dir.mkdir(exist_ok=True)
        timestamp = time.strftime("%Y%m%d-%H%M%S")
        file_path = results_dir / f"{exam_paper.id}_grading_{timestamp}.json"
        
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(results_to_save, f, ensure_ascii=False, indent=4)
        
        progress_bar.progress(1.0, text="阅卷完成！结果已保存。")
        st.success(f"批量阅卷完成！结果已保存至 `{file_path}`")
        
        time.sleep(1)
        st.rerun()
        
    except Exception as e:
        logger.error(f"批量阅卷失败: {e}", exc_info=True)
        st.error(f"批量阅卷过程中发生错误: {e}")
        progress_bar.empty()

def run_auto_recognition(exam_paper: ExamPaper, ocr_mode: str):
    answer_dir = project_root / "input_images" / "answer"
    if not answer_dir.is_dir() or not any(answer_dir.iterdir()):
        st.sidebar.error(f"答案目录 `{answer_dir}` 为空或不存在！")
        return

    image_files = sorted([f for f in answer_dir.glob("*") if f.suffix.lower() in ['.jpg', '.jpeg', '.png']])
    if not image_files:
        st.sidebar.warning(f"在 `{answer_dir}` 中未找到图片文件。")
        return

    sorted_questions = sorted(exam_paper.questions, key=lambda q: q.id)
    total_blanks = sum(q.num_blanks for q in sorted_questions)

    if len(image_files) < total_blanks:
        st.error(f"错误：图片数量不足。试卷需要 {total_blanks} 张图片，但只找到了 {len(image_files)} 张。")
        return

    st.session_state.grading_states = {}
    image_iterator = iter(image_files)
    recognizer = get_recognizer(ocr_mode)
    
    st.toast("开始自动识别...")
    overall_progress = st.progress(0, text="正在准备识别...")

    try:
        for i, q in enumerate(sorted_questions):
            progress_percentage = (i + 1) / len(sorted_questions)
            overall_progress.progress(progress_percentage, text=f"正在处理题目 {q.id} (需要 {q.num_blanks} 张图片)...")
            logger.info(f"Processing question {q.id}, requires {q.num_blanks} blanks.")

            state = get_question_state(q.id)
            images_for_question = []
            
            if q.num_blanks > 0:
                try:
                    for _ in range(q.num_blanks):
                        images_for_question.append(next(image_iterator))
                except StopIteration:
                    # This case is now pre-empted by the check above, but kept for safety
                    logger.error(f"Logic error: Ran out of images unexpectedly for question {q.id}")
                    st.warning(f"图片分配逻辑错误，处理提前中止。")
                    break
            
            state["assigned_images"] = images_for_question
            logger.info(f"Assigned {len(images_for_question)} images to question {q.id}.")

            if not images_for_question:
                # Initialize text as empty if no images are assigned (e.g., num_blanks is 0)
                st.session_state[f"edited_text_{q.id}"] = ""
                continue

            ocr_texts_for_question = []
            for img_path in images_for_question:
                try:
                    image = Image.open(img_path)
                    
                    # 根据 ocr_mode (例如 'qwen2-local', 'ali-api') 决定识别器类型
                    prompt = OcrPrompts.get_prompt(ocr_mode, q.question_type)

                    logger.info(f"Recognizing image {img_path.name} for question {q.id} with prompt: {prompt}")
                    ocr_text = recognizer.recognize(image, prompt)
                    
                    # 自动为识别结果中的LaTeX表达式添加定界符
                    processed_text = add_latex_delimiters(ocr_text or "")
                    ocr_texts_for_question.append(processed_text)
                except Exception as e:
                    error_msg = f"[{img_path.name} 识别失败: {e}]"
                    logger.error(error_msg)
                    ocr_texts_for_question.append(error_msg)
            
            final_text = "; ".join(filter(None, ocr_texts_for_question))
            st.session_state[f"edited_text_{q.id}"] = final_text
    
    except Exception as e:
        logger.error(f"自动化OCR处理失败: {e}", exc_info=True)
        st.error(f"自动化OCR处理过程中发生错误: {e}")
    finally:
        overall_progress.empty()
        st.toast("所有图片识别完成！")
        time.sleep(1)
        st.rerun()

# --- UI Components ---
def create_sidebar():
    st.sidebar.image(str(project_root / "data" / "a4-3xbblue.png"), use_container_width=True)
    st.sidebar.title("操作面板")

    st.sidebar.subheader("配置模型")
    ocr_mode = st.sidebar.selectbox("选择OCR识别方式", list(RECOGNIZER_MAP.keys()))
    grader_mode = st.sidebar.selectbox("选择LLM阅卷方式", list(GRADER_MAP.keys()))

    st.sidebar.subheader("选择试卷")
    if not st.session_state.exam_papers:
        st.sidebar.warning("`data` 目录无试卷模板，请先创建。")
        return None, None, None

    paper_options = {pid: p.name for pid, p in st.session_state.exam_papers.items()}
    selected_paper_id = st.sidebar.selectbox(
        "选择试卷模板",
        options=list(paper_options.keys()),
        format_func=lambda pid: f"{paper_options[pid]} ({pid})",
        key='paper_selector'
    )

    if selected_paper_id != st.session_state.get('selected_paper_id'):
        st.session_state.grading_states = {}
        st.session_state.selected_paper_id = selected_paper_id

    selected_paper = st.session_state.exam_papers.get(selected_paper_id)
    
    st.sidebar.subheader("执行操作")
    answer_dir = project_root / "input_images" / "answer"
    st.sidebar.info(f"将从此目录读取作答图片:\n`{answer_dir}`")
    
    if st.sidebar.button("开始识别", type="primary", use_container_width=True):
        if selected_paper:
            run_auto_recognition(selected_paper, ocr_mode)
        else:
            st.sidebar.error("请先选择一个试卷模板。")

    return selected_paper, ocr_mode, grader_mode

def display_question_ui(question: Question):
    st.markdown("---")
    state = get_question_state(question.id)
    
    col_q, col_a = st.columns(2)
    with col_q:
        st.subheader(f"题目 {question.id} ( {question.score}分)")
        st.markdown(question.content)
    with col_a:
        st.subheader("标准答案与解析")
        st.info(f"**答案:** {question.standard_answer}")
        if question.explanation:
            st.caption(f"**解析:** {question.explanation}")

    assigned_images = state.get("assigned_images", [])
    if assigned_images:
        st.subheader("作答图片")
        # 根据问题类型使用不同的图片布局
        if question.question_type in ['subjective', 'calculation']:
            # 主观题：居中显示第一张图片
            _, img_col, _ = st.columns([1, 2, 1])
            with img_col:
                st.image(str(assigned_images[0]), caption=f"主观题作答", use_container_width=True)
        else:
            # 填空题：并排显示所有图片
            cols = st.columns(len(assigned_images))
            for i, img_path in enumerate(assigned_images):
                with cols[i]:
                    st.image(str(img_path), caption=f"填空 {i+1}")

    # --- Row 1: Editing and Grading ---
    col_ocr, col_grade = st.columns(2)

    # Get the recognized text from session state
    text_key = f"edited_text_{question.id}"
    recognized_text = st.session_state.get(text_key, "")

    with col_ocr:
        st.subheader("识别结果 (可编辑)")
        # The text_area now consistently reflects the session state.
        # Its own return value is used for the preview below.
        edited_text = st.text_area(
            "识别结果",
            value=recognized_text, # Explicitly set value for robustness
            key=text_key,
            height=200,
            label_visibility="collapsed"
        )
    
    with col_grade:
        st.subheader("批阅结果")
        grade_info = state.get("grade_info")
        if grade_info:
            res = GradingResult(**grade_info)
            st.metric("得分", f"{res.score} / {res.max_score}")
            st.info(f"**给分理由:** {res.rationale}")
        else:
            st.info("待阅卷")

    # --- Row 2: Preview ---
    st.subheader("内容预览")
    with st.container(border=True):
        # Always display the text from the text area above
        st.markdown(edited_text)

def display_grading_button(exam_paper: ExamPaper, grader_mode: str):
    st.header("统一阅卷")
    st.info("请在上方逐一确认或修改每道题的OCR识别结果。确认无误后，点击下方按钮开始批量阅卷。")
    if st.button("开始批量阅卷", type="primary", use_container_width=True):
        run_batch_grading(exam_paper, grader_mode)

def grading_page():
    st.markdown("<h1 style='text-align: center;'>成人高考理科智慧阅卷</h1>", unsafe_allow_html=True)
    initialize_session_state()

    selected_paper, ocr_mode, grader_mode = create_sidebar()

    if not selected_paper:
        st.info("请在左侧面板选择一个试卷模板以开始。")
        st.stop()
    
    sorted_questions = sorted(selected_paper.questions, key=lambda q: q.id)
    for question in sorted_questions:
        get_question_state(question.id) # 确保所有问题的状态都被初始化
        display_question_ui(question)

    if any(st.session_state.get(f"edited_text_{q.id}") for q in selected_paper.questions):
        display_grading_button(selected_paper, grader_mode)

if __name__ == "__main__":
    grading_page() 