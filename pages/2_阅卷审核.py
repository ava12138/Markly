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
from utils.auth_manager import auth_manager

# 检查用户认证，要求用户必须登录
auth_manager.require_authentication()

# 将项目根目录添加到Python路径
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from utils.api_client import api_client
from schemas import ExamPaper, Question
from utils.session_manager import SessionManager
from ui.grading_components import GradingUIComponents as GradingUI
from ui.auth_components import AuthUIComponents as AuthUI

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 页面配置
st.set_page_config(page_title="阅卷审核", layout="wide")

# 添加CSS隐藏主页面的标题
st.markdown("""
<style>
/* 隐藏主页面标题 */
.main h1:first-child {
    display: none !important;
}

/* 确保侧边栏可见 */
section[data-testid="stSidebar"] {
    display: block !important;
}
</style>
""", unsafe_allow_html=True)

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

def run_single_recognition(exam_paper: ExamPaper, student: Dict, question: Question, ocr_mode: str):
    """单题识别流程"""
    with st.spinner(f"正在识别题目 {question.id}..."):
        try:
            # 获取图片路径
            try:
                image_path = api_client.assign_image(
                    exam_id=exam_paper.id, student_id=student['id'], question_id=question.id
                )
                if image_path:
                    st.session_state[f"current_image_path_{student['id']}_{question.id}"] = image_path
            except Exception as e:
                logger.error(f"分配图片失败(题目{question.id} 学生{student['id']}): {e}", exc_info=True)
                st.error(f"分配图片失败: {e}")
                return
            
            if not image_path:
                st.warning(f"题目 {question.id} 没有分配到图片")
                return
            
            img_path_obj = Path(image_path)
            if not img_path_obj.exists():
                logger.warning(f"图片不存在: {image_path}")
                return

            with open(img_path_obj, "rb") as _f:
                img_bytes = _f.read()

            try:
                text = api_client.ocr(
                    img_bytes,
                    mode=ocr_mode,
                    question_type=question.question_type,
                )
                
                # 第一阶段保存：识别完成后立即保存到数据库
                user_id = auth_manager.get_current_user_id() if auth_manager else None
                api_client.upsert_ocr_result(exam_paper.id, student['id'], question.id, text, user_id)
                
                # 更新session state
                session_key = SessionManager.get_editable_ocr_text_key(student['id'], question.id)
                st.session_state[session_key] = text
                
                st.toast(f"题目 {question.id} 识别完成！")
                st.rerun()

            except Exception as e:
                logger.error(f"OCR 调用失败(题目{question.id} 图片{image_path}): {e}", exc_info=True)
                st.error(f"OCR 调用失败: {e}")
            
        except Exception as e:
            logger.error(f"单题识别失败 - 题目 {question.id}: {e}", exc_info=True)
            st.error(f"题目 {question.id} 识别失败: {e}")

def run_single_grading(exam_paper: ExamPaper, student: Dict, question: Question, grader_mode: str):
    """单题阅卷流程"""
    with st.spinner(f"正在阅卷题目 {question.id}..."):
        try:
            # 获取答案文本
            session_key = SessionManager.get_editable_ocr_text_key(student['id'], question.id)
            current_text = st.session_state.get(session_key, "")
            user_id = auth_manager.get_current_user_id() if auth_manager else None
            
            if not current_text or not current_text.strip():
                st.warning(f"题目 {question.id} 没有答案内容，请先进行识别")
                return

            
            # 执行单题阅卷（后端 FastAPI）
            grade_items = api_client.grade(
                exam_id=exam_paper.id,
                answers=[{"question_id": question.id, "answer_text": current_text}],
                mode=grader_mode,
            )
            # grade_items 返回列表，此处只有 1 条
            grade_item = grade_items[0]

            # 更新session state和数据库
            api_client.record_grade(
                exam_id=exam_paper.id,
                student_id=student['id'],
                question_id=question.id,
                score=grade_item["score"],
                grader_comment=grade_item.get("grader_comment"),
                user_id=user_id,
            )
            api_client.update_student_total_score(exam_paper.id, student['id'])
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

        # 获取图片路径
        try:
            image_path = api_client.assign_image(
                exam_id=exam_paper.id, student_id=student['id'], question_id=question.id
            )
            if image_path:
                st.session_state[f"current_image_path_{student['id']}_{question.id}"] = image_path
        except Exception as e:
            logger.error(f"分配图片失败(题目{question.id} 学生{student['id']}): {e}", exc_info=True)
            st.error(f"分配图片失败: {e}")
            continue

        if not image_path:
            logger.info(f"学生 {student['id']} 的题目 {question.id} 没有分配到图片。")
            continue
         
        images_found_for_student = True
        
        try:
            img_path_obj = Path(image_path)
            if not img_path_obj.exists():
                logger.warning(f"图片不存在: {image_path}")
                continue
            
            with open(img_path_obj, "rb") as _f:
                img_bytes = _f.read()

            text = api_client.ocr(
                img_bytes,
                mode=ocr_mode,
                question_type=question.question_type,
            )
            # 顺序识别完毕
            user_id = auth_manager.get_current_user_id() if auth_manager else None
            api_client.record_ocr(exam_paper.id, student['id'], question.id, text, user_id)
        except Exception as e:
            logger.error(f"处理图片 {image_path} OCR 任务出错: {e}", exc_info=True)
            st.error(f"处理图片 {image_path} 时发生错误。")
        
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
            user_id = auth_manager.get_current_user_id() if auth_manager else None
            for question in questions_to_grade:
                session_key = SessionManager.get_editable_ocr_text_key(student['id'], question.id)
                modified_text = st.session_state.get(session_key, "")
                if modified_text:
                    api_client.record_ocr(exam_paper.id, student['id'], question.id, modified_text, user_id)
                    logger.info(f"保存修正后的OCR内容: 学生{student['id']}, 题目{question.id}")

            answers_payload = [
                {"question_id": q.id, "answer_text": ans}
                for q, ans in zip(questions_to_grade, student_answers)
            ]
            grade_items = api_client.grade(
                exam_id=exam_paper.id,
                student_id=student['id'],
                answers=answers_payload,
                mode=grader_mode,
                user_id=user_id,
            )
            # 保存评分结果到会话状态和数据库
            for gr in grade_items:
                api_client.record_grade(
                    exam_id=exam_paper.id,
                    student_id=student['id'],
                    question_id=gr["question_id"],
                    score=gr["score"],
                    grader_comment=gr.get("grader_comment"),
                    user_id=user_id,
                )
                st.session_state[SessionManager.get_score_key(student['id'], gr["question_id"])] = gr["score"]
                st.session_state[SessionManager.get_comment_key(student['id'], gr["question_id"])] = gr["grader_comment"]
            
            st.toast("阅卷完成！")
            st.rerun()
        except Exception as e:
            logger.error(f"UI阅卷过程中出错: {e}", exc_info=True)
            st.error(f"阅卷失败: {e}")

def get_or_select_display_student(selected_paper: ExamPaper) -> Optional[Dict]:
    """
    安全地从 session_state 获取当前选中的学生。
    选择和状态更新逻辑已经完全移至侧边栏组件中。
    """
    if not selected_paper:
        return None
    
    selected_student = st.session_state.get("selected_student")

    # 验证选中的学生是否属于当前活动试卷
    if selected_student and st.session_state.get("current_exam_id_for_students") == selected_paper.id:
        students_map = st.session_state.get("students_map", {})
        if selected_student.get("id") in students_map:
             return selected_student

    # 如果没有选中学生或学生不匹配，侧边栏会选择一个默认学生并触发 rerun，
    # 因此在这里返回 None 是安全的，页面会在下一次刷新时获得正确的学生。
    return None

def handle_batch_recognition(selected_paper: ExamPaper, display_student: Dict, ocr_mode: str, start_recognition: bool):
    """处理批量识别操作 - 改为串行识别"""
    if not start_recognition:
        return
    
    # 🔧 简化：直接使用串行识别，移除复杂的批处理逻辑
    st.info("📋 开始串行识别处理...")
    run_recognition_with_ui(selected_paper, display_student, ocr_mode)

def process_questions_and_single_operations(selected_paper, display_student, ocr_mode, grader_mode, sorted_questions):
    """处理题目显示和单题操作"""
    for question in sorted_questions:
        GradingUI.display_question_ui(question, display_student)
        
        # 使用UI组件处理单题操作
        operation_type, operation_question = GradingUI.handle_single_question_operations(question, display_student)
        
        if operation_type == 'single_ocr':
            run_single_recognition(selected_paper, display_student, operation_question, ocr_mode)
        elif operation_type == 'single_grade':
            run_single_grading(selected_paper, display_student, operation_question, grader_mode)

def handle_batch_grading(selected_paper: ExamPaper, display_student: Dict, grader_mode: str, sorted_questions: List[Question]):
    """处理批量阅卷的逻辑"""
    if GradingUI.check_and_display_batch_grading_button(selected_paper, display_student, sorted_questions):
        run_grading_with_ui(selected_paper, grader_mode)

def display_main_page():
    """主页面渲染逻辑"""
    # 使用包含回调的侧边栏函数，将学生选择器注入
    selected_paper, ocr_mode, grader_mode, start_recognition = GradingUI.create_sidebar(
        post_paper_selection_hook=GradingUI.display_sidebar_student_selector
    )

    # 主内容区
    if selected_paper:
        # 获取或选择要展示的学生
        display_student = get_or_select_display_student(selected_paper)
        # 显示用户信息和登出按钮
        AuthUI.show_user_info_topbar()
        if display_student:
            GradingUI.display_student_and_paper_info(selected_paper, display_student)
            
            # 批量识别请求现在由侧边栏的按钮触发
            handle_batch_recognition(selected_paper, display_student, ocr_mode, start_recognition)

            # 渲染题目列表及处理单题操作
            sorted_questions = sorted(selected_paper.questions, key=lambda q: q.id)
            process_questions_and_single_operations(selected_paper, display_student, ocr_mode, grader_mode, sorted_questions)

            # 处理批量阅卷请求
            handle_batch_grading(selected_paper, display_student, grader_mode, sorted_questions)
    else:
        st.info("请在左侧操作面板选择一份试卷以开始。")

# --- Main execution ---
display_main_page() 