import streamlit as st
import logging
from pathlib import Path
import sys
from typing import Dict, List, Tuple

from dotenv import load_dotenv

# 首先加载环境变量
project_root = Path(__file__).parent
load_dotenv(project_root / ".env")

# 将项目根目录添加到Python路径
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from utils.backend_client import grade, get_student_results, patch_ocr_text
from core.schemas import ExamPaper, Question
from utils.config_manager import ConfigManager
from utils.session_manager import SessionManager
from ui import GradingUIComponents as UIComponents
from utils.image_manager import ImageManager
from utils.backend_client import ocr as sync_ocr

logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def run_single_recognition(exam_paper: ExamPaper, student: Dict, question: Question, ocr_mode: str):
    """单题识别流程"""
    with st.spinner(f"正在识别题目 {question.id}..."):
        try:
            image_paths = ImageManager.assign_images_to_question(exam_paper.id, question.id, student['id'])
            if not image_paths:
                st.warning(f"题目 {question.id} 没有分配到图片")
                return
            
            ocr_texts_for_question = []
            for img_path in image_paths:
                if not img_path.exists():
                    logger.warning(f"图片不存在: {img_path}")
                    continue
                
                # 读取文件二进制内容（保持 PNG/JPEG 编码），避免 t​obytes() 原始像素导致解析失败
                with open(img_path, "rb") as _f:
                    img_bytes = _f.read()

                try:
                    text = sync_ocr(
                        img_bytes,
                        exam_id=exam_paper.id,
                        student_id=student['id'],
                        question_id=question.id,
                        mode=ocr_mode,
                        question_type=question.question_type,
                    )
                    ocr_texts_for_question.append(text)
                except Exception as e:
                    logger.error(f"OCR 调用失败(题目{question.id} 图片{img_path.name}): {e}", exc_info=True)
            
            # 第一阶段保存：识别完成后立即保存到数据库
            final_text = "; ".join(filter(None, ocr_texts_for_question))
            patch_ocr_text(exam_paper.id, student['id'], question.id, final_text)
            
            # 更新session state
            session_key = SessionManager.get_editable_ocr_text_key(student['id'], question.id)
            st.session_state[session_key] = final_text
            
            st.toast(f"题目 {question.id} 识别完成！")
            st.rerun()
            
        except Exception as e:
            logger.error(f"单题识别失败 - 题目 {question.id}: {e}", exc_info=True)
            st.error(f"题目 {question.id} 识别失败: {e}")

def run_single_grading(exam_paper: ExamPaper, student: Dict, question: Question, grader_mode: str):
    """单题阅卷流程"""
    with st.spinner(f"正在阅卷题目 {question.id}..."):
        try:
            # 获取答案文本
            session_key = SessionManager.get_editable_ocr_text_key(student['id'], question.id)
            answer_text = st.session_state.get(session_key, "")
            
            if not answer_text or not answer_text.strip():
                st.warning(f"题目 {question.id} 没有答案内容，请先进行识别")
                return
            
            # 第二阶段保存：阅卷前先保存用户修正过的OCR内容到数据库
            patch_ocr_text(exam_paper.id, student['id'], question.id, answer_text)
            logger.info(f"单题阅卷前保存修正内容: 学生{student['id']}, 题目{question.id}")

            # 执行单题阅卷（后端 FastAPI）
            grade_items = grade(
                exam_id=exam_paper.id,
                student_id=student['id'],
                answers=[{"question_id": question.id, "answer_text": answer_text}],
                mode=grader_mode,
            )
            # grade_items 返回列表，此处只有 1 条
            grade_item = grade_items[0]

            # 更新session state（数据库已由后端写入）
            st.session_state[SessionManager.get_score_key(student['id'], question.id)] = grade_item["score"]
            st.session_state[SessionManager.get_comment_key(student['id'], question.id)] = grade_item["grader_comment"]
            
            st.toast(f"题目 {question.id} 阅卷完成！得分: {grade_item['score']}/{question.score}")
            st.rerun()
            
        except Exception as e:
            logger.error(f"单题阅卷失败 - 题目 {question.id}: {e}", exc_info=True)
            st.error(f"题目 {question.id} 阅卷失败: {e}")

def collect_answers_from_state(exam_paper: ExamPaper, student_id: int) -> Tuple[List[Question], List[str]]:
    """从 st.session_state 中为指定学生收集所有题目的答案。"""
    questions_to_grade, student_answers = [], []
    for q in exam_paper.questions:
        session_key = SessionManager.get_editable_ocr_text_key(student_id, q.id)
        answer_text = st.session_state.get(session_key)
        if answer_text:
            questions_to_grade.append(q)
            student_answers.append(answer_text)
    return questions_to_grade, student_answers

def run_recognition_with_ui(exam_paper: ExamPaper, student: Dict, ocr_mode: str):
    """带有UI交互的识别流程，直接调用OCR服务。"""
    st.toast("开始识别当前学生的答题卡...")
    progress_bar = st.progress(0, "准备开始...")
    
    if not exam_paper.img_root_path or not Path(exam_paper.img_root_path).exists():
        st.error("试卷的图片根目录未配置或无效，无法进行识别。")
        progress_bar.empty()
        return
        
    questions_to_process = exam_paper.questions
    total_questions = len(questions_to_process)
                                                                                                
    images_found_for_student = False
    for i, question in enumerate(questions_to_process):
        progress_text = f"正在识别题目 {question.id} ({i+1}/{total_questions})"
        progress_bar.progress((i + 1) / total_questions, progress_text)

        image_paths = ImageManager.assign_images_to_question(exam_paper.id, question.id, student['id'])
        if not image_paths:
            logger.info(f"学生 {student['id']} 的题目 {question.id} 没有分配到图片。")
            continue
        
        images_found_for_student = True
        ocr_texts_for_question = []
        for img_path in image_paths:
            try:
                if not img_path.exists():
                    logger.warning(f"图片不存在: {img_path}")
                    continue
                
                with open(img_path, "rb") as _f:
                    img_bytes = _f.read()

                text = sync_ocr(
                    img_bytes,
                    exam_id=exam_paper.id,
                    student_id=student['id'],
                    question_id=question.id,
                    mode=ocr_mode,
                    question_type=question.question_type,
                )
                ocr_texts_for_question.append(text)
            except Exception as e:
                logger.error(f"准备图片 {img_path} OCR 任务出错: {e}", exc_info=True)
                st.error(f"准备图片 {img_path.name} 时发生错误。")
        
        # 顺序识别完毕
        final_text = "; ".join(filter(None, ocr_texts_for_question))
        patch_ocr_text(exam_paper.id, student['id'], question.id, final_text)

    progress_bar.empty()
    if not images_found_for_student:
        st.warning(f"学生 {student.get('name', student['id'])} 没有任何关联的答题卡图片，跳过识别。")
    else:
        st.success("识别完成！请检查识别结果，可手动修改。")

def run_grading_with_ui(exam_paper: ExamPaper, grader_mode: str):
    """带有UI交互的阅卷流程, 直接编排业务逻辑。"""
    student = st.session_state.get('selected_student')
    if not student:
        st.warning("请先选择一个学生。")
        return

    with st.spinner("正在调用大模型进行评分，请稍候..."):
        try:
            questions_to_grade, student_answers = collect_answers_from_state(exam_paper, student['id'])
            if not questions_to_grade:
                st.warning("没有可供评分的有效答案。")
                return

            # 第二阶段保存：在阅卷前先保存用户修正过的OCR内容到数据库
            st.toast("正在保存修正后的识别内容...")
            for question in questions_to_grade:
                session_key = SessionManager.get_editable_ocr_text_key(student['id'], question.id)
                modified_text = st.session_state.get(session_key, "")
                if modified_text:
                    patch_ocr_text(exam_paper.id, student['id'], question.id, modified_text)
                    logger.info(f"保存修正后的OCR内容: 学生{student['id']}, 题目{question.id}")

            answers_payload = [
                {"question_id": q.id, "answer_text": ans}
                for q, ans in zip(questions_to_grade, student_answers)
            ]
            grade_items = grade(
                exam_id=exam_paper.id,
                student_id=student['id'],
                answers=answers_payload,
                mode=grader_mode,
            )            
            # 保存评分结果到数据库和会话状态
            for gr in grade_items:
                st.session_state[SessionManager.get_score_key(student['id'], gr["question_id"])] = gr["score"]
                st.session_state[SessionManager.get_comment_key(student['id'], gr["question_id"])] = gr["grader_comment"]
            
            st.toast("阅卷完成！")
            st.rerun()
        except Exception as e:
            logger.error(f"UI阅卷过程中出错: {e}", exc_info=True)
            st.error(f"阅卷失败: {e}")

def initialize_app_state(project_root: Path):
    """初始化应用状态和配置"""
    # 页面配置
    icon_path = project_root / "data" / "a3-2jdxhblue.png"
    st.set_page_config(page_title="智慧阅卷", layout="wide", page_icon=icon_path)
    
    st.markdown("<h1 style='text-align: center;'>成人高考理科智慧阅卷</h1>", unsafe_allow_html=True)
    
    # 初始化管理器
    config_manager = ConfigManager(project_root)
    ui_components = UIComponents(project_root)
    
    # 应用自定义CSS样式
    ui_components._apply_custom_css()
    
    # 检查环境变量
    missing_vars = config_manager.get_missing_vars()
    if missing_vars:
        ui_components.display_env_config_warning(missing_vars)
    
    # 初始化会话状态
    SessionManager.initialize_unified_session_state(project_root)
    
    return config_manager, ui_components

def setup_sidebar_and_student_selection(ui_components):
    """设置侧边栏和学生选择"""
    selected_paper, ocr_mode, grader_mode = ui_components.create_sidebar_without_action()
    ui_components.display_sidebar_student_selector()
    start_recognition = ui_components.create_action_section_only(selected_paper)
    
    return selected_paper, ocr_mode, grader_mode, start_recognition

def get_or_select_display_student(selected_paper):
    """获取或选择要显示的学生"""
    if not selected_paper:
        st.info("请在左侧面板选择一个试卷模板以开始。")
        st.stop()
    
    # 决定展示哪个学生
    if not st.session_state.get('selected_student'):
        # 默认展示第一个学生
        display_student = ImageManager.get_display_student(selected_paper.id)
        if not display_student:
            st.warning("数据库中没有找到与该试卷关联的学生作答记录。请先执行图片扫描与入库操作。")
            return None
        st.session_state.selected_student = display_student
        try:
            results = get_student_results(selected_paper.id, display_student['id'])
            for item in results:
                key_text = SessionManager.get_editable_ocr_text_key(display_student['id'], item['question_id'])
                if item.get('recognized_text') is not None:
                    st.session_state[key_text] = item['recognized_text']
                key_score = SessionManager.get_score_key(display_student['id'], item['question_id'])
                if item.get('score') is not None:
                    st.session_state[key_score] = item['score']
                key_comment = SessionManager.get_comment_key(display_student['id'], item['question_id'])
                if item.get('grader_comment') is not None:
                    st.session_state[key_comment] = item['grader_comment']
        except Exception as exc:
            logger.warning(f"拉取学生结果失败，回退本地 DB: {exc}")
            SessionManager.load_student_results_to_state(selected_paper.id, display_student['id'])
        logger.info(f"自动选择第一个学生: ID={display_student['id']}, SecretCode={display_student['secret_code']}")
    else:
        display_student = st.session_state.selected_student

    return display_student

def handle_batch_recognition(selected_paper, display_student, ocr_mode, start_recognition):
    """处理批量识别操作"""
    if start_recognition:
        run_recognition_with_ui(selected_paper, display_student, ocr_mode)

def process_questions_and_single_operations(selected_paper, display_student, ocr_mode, grader_mode, ui_components):
    """处理题目显示和单题操作"""
    sorted_questions = sorted(selected_paper.questions, key=lambda q: q.id)
    for question in sorted_questions:
        ui_components.display_question_ui(question, display_student)
        
        # 使用UI组件处理单题操作
        operation_type, operation_question = ui_components.handle_single_question_operations(question, display_student)
        
        if operation_type == 'single_ocr':
            run_single_recognition(selected_paper, display_student, operation_question, ocr_mode)
        elif operation_type == 'single_grade':
            run_single_grading(selected_paper, display_student, operation_question, grader_mode)
    
    return sorted_questions

def handle_batch_grading(selected_paper, display_student, grader_mode, sorted_questions, ui_components):
    """处理批量阅卷操作"""
    if ui_components.check_and_display_batch_grading_button(selected_paper, display_student, sorted_questions):
        run_grading_with_ui(selected_paper, grader_mode)

def display_main_page():
    """显示主页面 - 重构后的主函数"""
    # 1. 初始化应用状态
    config_manager, ui_components = initialize_app_state(project_root)
    
    # 2. 设置侧边栏和学生选择
    selected_paper, ocr_mode, grader_mode, start_recognition = setup_sidebar_and_student_selection(ui_components)
    
    # 3. 获取要显示的学生
    display_student = get_or_select_display_student(selected_paper)
    if not display_student:
        return
    
    # 4. 显示学生和试卷信息
    ui_components.display_student_and_paper_info(selected_paper, display_student)
    
    # 5. 处理批量识别
    handle_batch_recognition(selected_paper, display_student, ocr_mode, start_recognition)
    
    # 6. 处理题目显示和单题操作
    sorted_questions = process_questions_and_single_operations(selected_paper, display_student, ocr_mode, grader_mode, ui_components)
    
    # 7. 处理批量阅卷
    handle_batch_grading(selected_paper, display_student, grader_mode, sorted_questions, ui_components)

if __name__ == "__main__":
    display_main_page() 