import streamlit as st
import logging
from pathlib import Path
import sys
from dotenv import load_dotenv
from io import BytesIO

# --- 初始化与导入 ---
# 首先设置项目根目录和Python路径
project_root = Path(__file__).parent.parent
load_dotenv(project_root / ".env")

# 将项目根目录添加到Python路径
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# 现在可以安全导入项目模块
from ui.base_components import BaseUIComponents
from utils.file_utils import save_exam_paper
from ui.auth_components import AuthUIComponents as AuthUI

from services.auth_service import auth_manager
from services.session_service import SessionManager
from ui.paper_input_components import PaperInputUIComponents as PaperInputUI
from schemas import ExamPaper
from services import RecognitionService, ExamService

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 初始化全局会话状态（含 ConfigManager）
SessionManager.initialize_base_session_state(project_root)
SessionManager.initialize_paper_input_page_state()

st.set_page_config(
    page_title="试卷与答案录入", 
    layout="wide", 
    page_icon="📝",
    initial_sidebar_state="expanded")
BaseUIComponents._apply_custom_css()

missing_vars = st.session_state.config_manager.get_missing_vars()
BaseUIComponents.display_env_config_warning(missing_vars)

# -------- 可用模式（通过API获取并缓存） --------
available_modes = SessionManager.get_available_modes()
ocr_modes = available_modes.get("ocr_modes", [])

# 默认 OCR 模式 remote 优先
if st.session_state.current_ocr_mode is None:
    preferred = ['remote', 'api', 'local']
    st.session_state.current_ocr_mode = next(
        (m for m in preferred if m in ocr_modes),
        ocr_modes[0] if ocr_modes else 'remote'
    )

def handle_save(form_data: dict):
    """根据表单数据执行保存逻辑：后端API + 本地JSON备份。"""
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
        questions=st.session_state.questions,
    )

    api_saved, json_saved = False, False

    # 1. 保存到后端数据库
    try:
        exam_data = {
            "exam_paper": exam_paper.model_dump() if hasattr(exam_paper, "model_dump") else exam_paper,
            "img_root_path": img_root_path
        }
        ExamService.create_exam(exam_data)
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
    # 清除缓存以强制重新加载
    if 'available_papers' in st.session_state:
        del st.session_state.available_papers
    SessionManager.reset_paper_input_state()
    st.rerun()


def display_paper_input_page():
    """显示试卷录入主页面"""
    # 权限检查
    auth_manager.require_role("teacher")

    # 侧边栏
    ocr_mode, req_paper_ocr, req_answer_ocr = PaperInputUI.create_paper_input_sidebar()
    
    # 显示统一的用户信息栏
    AuthUI.show_unified_user_info_bar()
    
    # 根据工作模式处理不同的逻辑
    work_mode = st.session_state.get("work_mode", "新建试卷")
    
    if work_mode == "补充答案":
        handle_answer_supplement_mode(ocr_mode, req_answer_ocr)
    else:
        handle_new_exam_mode(ocr_mode, req_paper_ocr, req_answer_ocr)


def handle_new_exam_mode(ocr_mode: str, req_paper_ocr: bool, req_answer_ocr: bool):
    """处理新建试卷模式的逻辑"""
    if req_paper_ocr and st.session_state.paper_image:
        with st.spinner("正在识别试卷..."):
            try:
                buffer = BytesIO()
                st.session_state.paper_image.save(buffer, format="JPEG")
                img_bytes = buffer.getvalue()
                st.session_state.ocr_text_paper = RecognitionService.ocr_single_image(
                    img_bytes,
                    mode=ocr_mode, question_type="subjective",
                )
            except Exception as e:
                st.error(f"OCR识别失败: {e}")

    if req_answer_ocr and st.session_state.answer_image:
        with st.spinner("正在识别答案..."):
            try:
                buffer = BytesIO()
                st.session_state.answer_image.save(buffer, format="JPEG")
                img_bytes = buffer.getvalue()
                st.session_state.ocr_text_answer = RecognitionService.ocr_single_image(
                    img_bytes,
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


def handle_answer_supplement_mode(ocr_mode: str, req_answer_ocr: bool):
    """处理补充答案模式的逻辑"""
    # 检查是否已选择试卷
    if not st.session_state.get("selected_exam_for_answer"):
        st.warning("请先在侧边栏选择要补充答案的试卷")
        return
    
    exam_detail = st.session_state.get("exam_for_answer_supplement")
    if not exam_detail:
        st.error("无法加载试卷详情")
        return
    
    st.header(f"为试卷《{exam_detail['name']}》补充标准答案")
    
    # 处理答案OCR识别
    if req_answer_ocr and st.session_state.get("answer_supplement_image"):
        with st.spinner("正在识别答案..."):
            try:
                buffer = BytesIO()
                st.session_state.answer_supplement_image.save(buffer, format="JPEG")
                img_bytes = buffer.getvalue()
                recognized_text = RecognitionService.ocr_single_image(
                    img_bytes,
                    mode=ocr_mode, question_type="subjective",
                )
                st.session_state.supplement_ocr_result = recognized_text
                st.success("答案识别完成！")
            except Exception as e:
                st.error(f"OCR识别失败: {e}")
    
    # 显示识别结果
    if st.session_state.get("supplement_ocr_result"):
        st.subheader("识别结果")
        st.text_area(
            "识别出的答案文本",
            value=st.session_state.supplement_ocr_result,
            height=200,
            key="supplement_ocr_display"
        )
    
    # 显示题目列表和答案编辑
    display_answer_supplement_editor(exam_detail)


def display_answer_supplement_editor(exam_detail: dict):
    """显示答案补充编辑器"""
    st.subheader("题目列表与答案编辑")
    
    questions = exam_detail.get("questions", [])
    if not questions:
        st.warning("该试卷暂无题目")
        return
    
    # 创建题目选择和编辑界面
    for i, question in enumerate(questions):
        question_id = question.get('id') or question.get('question_id')  # 兼容两种字段名
        with st.expander(f"题目 {question_id} (分值: {question['score']}分)", 
                        expanded=not question.get('standard_answer')):
            
            # 显示题目内容
            st.write("**题目内容:**")
            st.write(question.get('content', '暂无内容'))
            
            # 使用两列布局：标准答案和解析
            col1, col2 = st.columns(2)
            
            with col1:
                # 编辑标准答案
                current_answer = question.get('standard_answer', '')
                
                # 检查是否需要使用OCR结果填入答案
                ocr_fill_answer_key = f"ocr_fill_answer_{question_id}"
                if st.session_state.get(ocr_fill_answer_key):
                    current_answer = st.session_state.supplement_ocr_result
                    st.session_state[ocr_fill_answer_key] = False  # 重置标志
                
                new_answer = st.text_area(
                    "标准答案",
                    value=current_answer,
                    height=120,
                    key=f"answer_edit_{question_id}",
                    placeholder="请输入或粘贴标准答案..."
                )
                
                # 如果有识别结果，提供快速填入按钮
                if st.session_state.get("supplement_ocr_result"):
                    if st.button(f"使用识别结果填入答案", key=f"use_ocr_answer_{question_id}"):
                        st.session_state[ocr_fill_answer_key] = True
                        st.rerun()
            
            with col2:
                # 编辑解析
                current_explanation = question.get('explanation', '')
                
                # 检查是否需要使用OCR结果填入解析
                ocr_fill_explanation_key = f"ocr_fill_explanation_{question_id}"
                if st.session_state.get(ocr_fill_explanation_key):
                    current_explanation = st.session_state.supplement_ocr_result
                    st.session_state[ocr_fill_explanation_key] = False  # 重置标志
                
                new_explanation = st.text_area(
                    "评分解析",
                    value=current_explanation,
                    height=120,
                    key=f"explanation_edit_{question_id}",
                    placeholder="请输入评分标准或解析说明..."
                )
                
                # 如果有识别结果，提供快速填入按钮
                if st.session_state.get("supplement_ocr_result"):
                    if st.button(f"使用识别结果填入解析", key=f"use_ocr_explanation_{question_id}"):
                        st.session_state[ocr_fill_explanation_key] = True
                        st.rerun()
            
            # 保存按钮区域
            col_save1, col_save2, col_save3 = st.columns([1, 1, 1])
            
            with col_save1:
                # 保存单个题目答案
                if st.button(f"保存答案", key=f"save_answer_{question_id}"):
                    if new_answer.strip():
                        try:
                            # 调用服务更新单个题目答案
                            ExamService.update_question_answer(
                                exam_detail['id'],
                                question_id,
                                new_answer.strip()
                            )
                            st.success(f"题目 {question_id} 答案已保存")
                            # 更新本地缓存
                            question['standard_answer'] = new_answer.strip()
                            st.rerun()
                        except Exception as e:
                            st.error(f"保存答案失败: {e}")
                    else:
                        st.warning("答案不能为空")
            
            with col_save2:
                # 保存单个题目解析
                if st.button(f"保存解析", key=f"save_explanation_{question_id}"):
                    try:
                        # 调用服务更新单个题目解析
                        ExamService.update_question_answer(
                            exam_detail['id'],
                            question_id,
                            question.get('standard_answer', ''),  # 保持原答案不变
                            explanation=new_explanation.strip() if new_explanation.strip() else None
                        )
                        st.success(f"题目 {question_id} 解析已保存")
                        # 更新本地缓存
                        question['explanation'] = new_explanation.strip() if new_explanation.strip() else None
                        st.rerun()
                    except Exception as e:
                        st.error(f"保存解析失败: {e}")
            
            with col_save3:
                # 保存答案和解析
                if st.button(f"保存全部", key=f"save_both_{question_id}"):
                    if new_answer.strip():
                        try:
                            # 调用服务同时更新答案和解析
                            ExamService.update_question_answer(
                                exam_detail['id'],
                                question_id,
                                new_answer.strip(),
                                explanation=new_explanation.strip() if new_explanation.strip() else None
                            )
                            st.success(f"题目 {question_id} 答案和解析已保存")
                            # 更新本地缓存
                            question['standard_answer'] = new_answer.strip()
                            question['explanation'] = new_explanation.strip() if new_explanation.strip() else None
                            st.rerun()
                        except Exception as e:
                            st.error(f"保存失败: {e}")
                    else:
                        st.warning("答案不能为空")
    
    # 批量保存所有修改
    st.markdown("---")
    if st.button("批量保存所有答案", type="primary", use_container_width=True):
        handle_batch_answer_save(exam_detail)

def handle_batch_answer_save(exam_detail: dict):
    """处理批量保存答案和解析"""
    try:
        # 收集所有修改的答案和解析
        updated_items = []
        questions = exam_detail.get("questions", [])
        
        for question in questions:
            question_id = question.get('id') or question.get('question_id')
            
            # 检查答案是否有修改
            answer_session_key = f"answer_edit_{question_id}"
            new_answer = st.session_state.get(answer_session_key, '').strip()
            answer_changed = new_answer and new_answer != question.get('standard_answer', '')
            
            # 检查解析是否有修改
            explanation_session_key = f"explanation_edit_{question_id}"
            new_explanation = st.session_state.get(explanation_session_key, '').strip()
            explanation_changed = new_explanation != question.get('explanation', '')
            
            # 如果有任何修改，添加到更新列表
            if answer_changed or explanation_changed:
                item = {
                    "question_id": question_id,
                    "answer": new_answer if answer_changed else question.get('standard_answer', ''),
                    "explanation": new_explanation if new_explanation else None
                }
                updated_items.append(item)
        
        if not updated_items:
            st.warning("没有检测到答案或解析修改")
            return
        
        # 调用批量更新服务
        ExamService.batch_update_answers(exam_detail['id'], updated_items)
        
        # 更新本地缓存
        for item in updated_items:
            question_id = item['question_id']
            for question in questions:
                if (question.get('id') or question.get('question_id')) == question_id:
                    if item['answer']:
                        question['standard_answer'] = item['answer']
                    if item['explanation'] is not None:
                        question['explanation'] = item['explanation']
                    break
        
        st.success(f"成功保存 {len(updated_items)} 个题目的答案和解析")
        st.rerun()
        
    except Exception as e:
        st.error(f"批量保存失败: {e}")


# --- 主程序入口 ---
display_paper_input_page()