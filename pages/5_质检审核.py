import streamlit as st
import logging
from pathlib import Path
import sys
import json
from typing import Dict, List, Tuple, Optional

from dotenv import load_dotenv
from ui.base_components import BaseUIComponents

# 确保项目根目录在Python路径中
project_root = Path(__file__).parent.parent
load_dotenv(project_root / ".env")

# 添加项目根目录到Python路径
sys.path.insert(0, str(project_root))
from services.auth_service import auth_manager
from services.result_service import ResultService

# 用户认证检查
auth_manager.require_authentication()

# 确保项目根目录在Python路径中
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from schemas import ExamPaper
from services.session_service import SessionManager
from services.exam_service import ExamService
from ui.grading_components import GradingUIComponents as GradingUI
from ui.auth_components import AuthUIComponents as AuthUI
from ui.global_components import GlobalUIComponents

# 导入临时函数
sys.path.insert(0, str(project_root))
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

st.set_page_config(
    page_title="质检审核",
    page_icon="🔍",
    layout="wide"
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
# 初始化阅卷页面状态（包含exam_papers等必要字段）
SessionManager.initialize_grading_page_state(project_root)

# 初始化质检审核专用状态
if "quality_inspection_mode" not in st.session_state:
    st.session_state.quality_inspection_mode = {
        "students_data": [],
        "current_student_index": 0,
        "current_exam_id_loaded_for": None,
        "current_filters_loaded_for": None
    }

# 样式与环境检查
BaseUIComponents._apply_custom_css()
missing_vars = st.session_state.config_manager.get_missing_vars()
BaseUIComponents.display_env_config_warning(missing_vars)

def get_selected_paper(exam_id: str) -> Optional[ExamPaper]:
    """通过ID查找试卷对象"""
    if not exam_id or not st.session_state.exam_papers:
        return None
    return st.session_state.exam_papers.get(exam_id)

def display_quality_inspection_sidebar(selected_paper):
    """
    质检审核侧边栏，设置默认筛选条件
    
    Args:
        selected_paper: 选中的试卷对象
        
    Returns:
        Tuple: (对比类型, 对比标志列表, 题目ID列表, 学生密号列表)
    """
    st.sidebar.subheader("🔍 质检筛选条件")
    
    # 对比类型选择（默认单题对比）
    comparison_type = st.sidebar.selectbox(
        "对比类型",
        options=["item", "total"],
        format_func=lambda x: "单题对比" if x == "item" else "总分对比",
        index=0,  # 默认选择单题对比
        key="quality_comparison_type"
    )
    
    # 题目选择（默认选择第一个题目）
    question_ids = []
    selected_question = None
    if selected_paper and selected_paper.questions:
        questions = sorted(selected_paper.questions, key=lambda q: q.id)
        
        # 默认选择第一个题目
        default_index = 0
        selected_question = st.sidebar.selectbox(
            "选择题目",
            options=questions,
            format_func=lambda q: f"题目 {q.id} ({q.score}分)",
            index=default_index,
            key="quality_selected_question"
        )
        if selected_question:
            question_ids = [selected_question.id]
    
    # 对比标志选择（默认异常）
    compare_flag = st.sidebar.selectbox(
        "筛选标志",
        options=[3, 0, 1, 2, 4, 5],  # 将异常放在第一位，添加高质量和奖励分
        format_func=lambda x: {
            0: "不一致",
            1: "一致", 
            2: "阈值内",
            3: "异常",
            4: "高质量",
            5: "奖励分"
        }.get(x, str(x)),
        index=0,  # 默认选择异常（列表第一个）
        key="quality_compare_flag"
    )
    
    # 将单个标志转换为列表格式，保持与后端API的兼容性
    compare_flags = [compare_flag]
    
    # 学生密号输入（可选）
    secret_codes_input = st.sidebar.text_input(
        "学生密号（可选，多个用逗号分隔）",
        key="quality_secret_codes_input",
        help="留空表示不限制学生密号"
    )
    
    # 处理学生密号
    secret_codes = []
    if secret_codes_input.strip():
        secret_codes = [code.strip() for code in secret_codes_input.split(",") if code.strip()]
    
    return comparison_type, compare_flags, question_ids, secret_codes, selected_question

def load_quality_inspection_data(exam_id: str, comparison_type: str, compare_flags: List[int], question_ids: List[int], secret_codes: List[str]):
    """
    加载质检审核数据 - 支持智能分页加载
    
    Args:
        exam_id: 试卷ID
        comparison_type: 对比类型
        compare_flags: 对比标志列表
        question_ids: 题目ID列表
        secret_codes: 学生密号列表
        
    Returns:
        Dict: 包含学生数据和分页信息的字典
    """
    mode_state = st.session_state.quality_inspection_mode
    
    # 构建筛选条件标识
    filters_key = f"{comparison_type}_{compare_flags}_{question_ids}_{secret_codes}"
    
    # 检查是否需要重新加载数据
    should_load = (
        mode_state.get("current_exam_id_loaded_for") != exam_id or
        mode_state.get("current_filters_loaded_for") != filters_key
    )
    
    if should_load:
        with st.spinner("正在加载质检数据..."):
            try:
                # 首次加载，获取第一页数据和总数信息
                response_data = ResultService.get_results_by_comparison(
                    exam_id=exam_id,
                    comparison_type=comparison_type,
                    compare_flags=compare_flags,
                    question_ids=question_ids,
                    secret_codes=secret_codes,
                    page=1,
                    page_size=20  # 每页20条
                )
                
                # 提取学生数据列表和分页信息
                students_page1 = response_data.get("students", []) if isinstance(response_data, dict) else []
                pagination = response_data.get("pagination", {}) if isinstance(response_data, dict) else {}
                page_size = pagination.get("page_size", 20)
                total_records = pagination.get("total_records", len(students_page1))
                
                # 预分配列表以支持任意跳转，不触发索引越界
                students_data = [None] * max(total_records, len(students_page1))
                # 填充第一页数据到正确位置
                start = 0
                for i, item in enumerate(students_page1):
                    if start + i < len(students_data):
                        students_data[start + i] = item
                
                # 更新会话状态
                mode_state["students_data"] = students_data
                mode_state["current_student_index"] = 0
                mode_state["current_exam_id_loaded_for"] = exam_id
                mode_state["current_filters_loaded_for"] = filters_key
                mode_state["pagination"] = pagination
                mode_state["page_size"] = page_size
                mode_state["loaded_pages"] = [1]  # 记录已加载的页面
                # 保存结构化筛选条件，避免后续用 eval 解析字符串
                mode_state["filters_struct"] = {
                    "comparison_type": comparison_type,
                    "compare_flags": compare_flags,
                    "question_ids": question_ids,
                    "secret_codes": secret_codes
                }
                
                logger.info(f"加载质检数据成功，总共 {total_records} 个学生，当前加载 {len(students_page1)} 个")
                
            except Exception as e:
                logger.error(f"加载质检数据失败: {e}")
                st.error(f"加载数据失败: {e}")
                mode_state["students_data"] = []
                mode_state["pagination"] = {}
                mode_state["loaded_pages"] = []
    
    return {
        "students_data": mode_state.get("students_data", []),
        "pagination": mode_state.get("pagination", {}),
        "loaded_pages": mode_state.get("loaded_pages", [])
    }

# 新增：确保任意索引所在页数据已加载（无内层 rerun）
def ensure_data_for_index(target_index: int):
    mode_state = st.session_state.quality_inspection_mode
    students_data = mode_state.get("students_data", [])
    pagination = mode_state.get("pagination", {})
    total_records = pagination.get("total_records", len(students_data))
    page_size = mode_state.get("page_size", pagination.get("page_size", 20))
    loaded_pages = mode_state.get("loaded_pages", [])
    exam_id = mode_state.get("current_exam_id_loaded_for", "")
    filters = mode_state.get("filters_struct", {})
    
    if total_records <= 0:
        # 若总数未知，保守处理
        total_records = len(students_data)
    if target_index < 0 or target_index >= total_records:
        return
    
    target_page = (target_index // page_size) + 1
    if target_page in loaded_pages:
        return
    
    try:
        with st.spinner(f"正在加载第 {target_page} 页数据..."):
            response_data = ResultService.get_results_by_comparison(
                exam_id=exam_id,
                comparison_type=filters.get("comparison_type"),
                compare_flags=filters.get("compare_flags"),
                question_ids=filters.get("question_ids"),
                secret_codes=filters.get("secret_codes"),
                page=target_page,
                page_size=page_size
            )
            new_students = response_data.get("students", [])
            start = (target_page - 1) * page_size
            
            # 若尚未预分配则扩容到足够长度
            if len(students_data) < max(total_records, start + len(new_students)):
                grow_to = max(total_records, start + len(new_students))
                students_data.extend([None] * (grow_to - len(students_data)))
            
            for i, item in enumerate(new_students):
                idx = start + i
                if idx < len(students_data):
                    students_data[idx] = item
            
            mode_state["students_data"] = students_data
            mode_state["loaded_pages"] = loaded_pages + [target_page]
            logger.info(f"成功加载第 {target_page} 页，填充 {len(new_students)} 条到 {start}-{start+len(new_students)-1}")
    except Exception as e:
        logger.error(f"加载第 {target_page} 页数据失败: {e}")
        st.error(f"加载更多数据失败: {e}")

def display_quality_inspection_navigation(data_result):
    """
    显示质检审核的导航控件 - 支持智能分页加载和键盘导航
    
    Args:
        data_result: 包含学生数据和分页信息的字典
        
    Returns:
        当前选中的学生数据
        
    键盘快捷键:
        - 左箭头键 (←): 上一条
        - 右箭头键 (→): 下一条
    """
    students_data = data_result.get("students_data", [])
    pagination = data_result.get("pagination", {})
    loaded_pages = data_result.get("loaded_pages", [])
    
    mode_state = st.session_state.quality_inspection_mode
    
    if not students_data:
        return None
    
    current_index = mode_state["current_student_index"]
    total_records = pagination.get("total_records", len(students_data))
    page_size = mode_state.get("page_size", pagination.get("page_size", 20))
    
    # 校正索引并确保对应页数据已加载
    if total_records <= 0:
        total_records = len(students_data)
    if current_index < 0:
        current_index = 0
    elif current_index >= total_records:
        current_index = max(0, total_records - 1)
    mode_state["current_student_index"] = current_index
    
    # 智能确保当前索引所在页的数据已加载
    ensure_data_for_index(current_index)
    students_data = mode_state.get("students_data", students_data)

    # 检查是否需要加载更多数据 —— 重写为委托到通用函数
    def load_more_data_if_needed(target_index):
        ensure_data_for_index(target_index)
    
    # 添加键盘导航支持 - 质检审核页面专用实现
    import streamlit.components.v1 as components
    
    # 计算按钮状态（基于总记录数）
    prev_disabled = (current_index == 0)
    next_disabled = (current_index >= total_records - 1)
    
    # 生成页面唯一标识符
    page_id = "quality_inspection_page"
    
    # 嵌入JavaScript代码实现键盘导航 - 质检审核页面专用版本
    keyboard_js = f"""
    <script>
    (function() {{
        const listenerId = 'qualityInspectionKeyboardListener_{page_id}';
        if (window[listenerId]) {{ return; }}
        window[listenerId] = true;

        const rootDoc = (window.parent && window.parent.document && window.parent !== window)
            ? window.parent.document
            : document;

        function isInputActive() {{
            const ae = rootDoc.activeElement || document.activeElement;
            const role = ae ? ae.getAttribute('role') : null;
            return ae && (
                ae.tagName === 'INPUT' ||
                ae.tagName === 'TEXTAREA' ||
                ae.contentEditable === 'true' ||
                role === 'textbox'
            );
        }}

        function isQualityPage() {{
            try {{
                const t = rootDoc.title || document.title || '';
                return t.includes('质检审核');
            }} catch (e) {{
                return true;
            }}
        }}

        function handleKey(e) {{
            if (!isQualityPage()) {{ return; }}
            if (isInputActive()) {{ return; }}

            if (e.key === 'ArrowLeft') {{
                e.preventDefault(); e.stopPropagation();
                const nodes = rootDoc.querySelectorAll('button, [role="button"]');
                for (const node of nodes) {{
                    const text = (node.textContent || node.innerText || '').trim();
                    if (text.includes('⬅️') && text.includes('上一条')) {{
                        node.click();
                        return;
                    }}
                }}
            }} else if (e.key === 'ArrowRight') {{
                e.preventDefault(); e.stopPropagation();
                const nodes = rootDoc.querySelectorAll('button, [role="button"]');
                for (const node of nodes) {{
                    const text = (node.textContent || node.innerText || '').trim();
                    if (text.includes('下一条') && text.includes('➡️')) {{
                        node.click();
                        return;
                    }}
                }}
            }}
        }}

        rootDoc.addEventListener('keydown', handleKey, true);
        try {{ window.focus(); if (window.parent && window.parent.focus) window.parent.focus(); }} catch (err) {{}}
    }})();
    </script>
    """

    # 渲染键盘监听器（隐藏组件）
    components.html(keyboard_js, height=0)

    # 导航控件 - 与人工阅卷页面保持一致的样式
    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col1:
        # 使用容器来实现垂直居中
        st.html("<div style='height: 60px; display: flex; align-items: center;'>")
        if st.button("⬅️ 上一条", use_container_width=True, disabled=prev_disabled, key="quality_prev_btn"):
            mode_state["current_student_index"] = max(0, current_index - 1)
            st.rerun()
        st.html("</div>")
    
    with col2:
        # 跳转功能 - 使用与输入框相同的列宽比例
        jump_col1, jump_col2, jump_col3 = st.columns([0.5, 3, 0.5])
        with jump_col2:
            # 进度显示 - 调整宽度与下面的输入框匹配
            st.html(
                f"""
                <div style='
                    text-align: center; 
                    font-size: 16px; 
                    font-weight: bold; 
                    color: #1f77b4; 
                    background-color: #f0f8ff; 
                    padding: 6px 12px; 
                    border-radius: 6px; 
                    border: 2px solid #1f77b4; 
                    margin-bottom: 8px;
                    width: 100%;
                    box-sizing: border-box;
                '>
                    进度: {current_index + 1} / {total_records} 
                </div>
                """
            )
            
            # 跳转输入框
            target_index = st.number_input(
                "跳转到",
                min_value=1,
                max_value=total_records,
                value=current_index + 1,
                step=1,
                key="quality_jump_to_index",
                help="输入要跳转到的学生序号",
                label_visibility="collapsed"
            )
            
            if st.button("跳转", use_container_width=True, key="quality_jump_btn"):
                new_index = target_index - 1  # 转换为0基索引
                if 0 <= new_index < total_records:
                    # 确保所需页已加载（不在此处rerun）
                    load_more_data_if_needed(new_index)
                    mode_state["current_student_index"] = new_index
                    st.rerun()
            
            # 显示加载状态（基于已加载页计算）
            loaded_pages = mode_state.get("loaded_pages", [])
            loaded_count = sum(min(page_size, total_records - ((p - 1) * page_size)) for p in loaded_pages)
            if loaded_count < total_records:
                st.markdown(
                    f"<div style='text-align: center; margin-top: 4px; font-size: 0.8em; color: #888;'>已加载: {loaded_count} / {total_records}</div>",
                    unsafe_allow_html=True
                )
    
    with col3:
        # 使用容器来实现垂直居中
        st.html("<div style='height: 60px; display: flex; align-items: center;'>")
        if st.button("下一条 ➡️", use_container_width=True, disabled=next_disabled, key="quality_next_btn"):
            next_index = current_index + 1
            # 确保所需页已加载（不在此处rerun）
            load_more_data_if_needed(next_index)
            mode_state["current_student_index"] = next_index
            st.rerun()
        st.html("</div>")
    
    # 返回当前学生（若刚加载则刷新显示）
    current_student = students_data[current_index]
    if current_student is None:
        st.rerun()
    return current_student

def display_quality_inspection_content(exam_paper, student, selected_question, user_id):
    """
    显示质检审核的内容区域 - 使用标准的阅卷UI组件
    
    Args:
        exam_paper: 试卷对象
        student: 学生数据
        selected_question: 选中的题目对象
        user_id: 当前用户ID
    """
    if not selected_question:
        st.warning("请选择题目")
        return
    
    # 设置必要的会话状态
    st.session_state.selected_exam_id = exam_paper.id
    
    # 通过secret_code获取student_id（质检对比数据只返回secret_code）
    from db.student_repo import get_student_by_secret_code
    student_info = get_student_by_secret_code(exam_paper.id, student["secret_code"])
    if not student_info:
        st.error(f"未找到密号为 {student['secret_code']} 的学生")
        return
    
    student_id = student_info["id"]
    
    # 构造临时学生对象（符合GradingUI的期望格式）
    temp_student_obj = {
        "id": student_id,
        "secret_code": student["secret_code"]
    }
    
    # 使用标准的阅卷UI组件
    key_prefix = f"quality_{student_id}"
    
    # 预加载数据到会话状态中，包括图片URL
    try:
        SessionManager.get_and_cache_single_result(
            exam_id=exam_paper.id,
            student_id=student_id,
            question_id=selected_question.id,
            key_prefix=key_prefix
        )
    except Exception as e:
        logger.error(f"为题目 {selected_question.id} 加载数据时出错: {e}")
        # 即使失败，也继续渲染UI框架
    
    # 从会话状态中获取图片URL（由get_and_cache_single_result设置）
    image_url = st.session_state.get(f"image_url_{student_id}_{selected_question.id}")
    
    # 显示题目头部信息
    st.subheader(f"题目 {selected_question.id} （{selected_question.score}分）")
    with st.container(border=True):
        st.markdown(selected_question.content)
    
    # 显示当前学生信息和质检状态
    flags_str = ", ".join([
        {0: "不一致", 1: "一致", 2: "阈值内", 3: "异常", 4: "高质量", 5: "奖励分"}.get(flag, str(flag))
        for flag in student.get("flags", [])
    ])
    if flags_str:
        st.info(f"当前正在质检学生: **{student['secret_code']}** - 筛选标志: {flags_str}")
    else:
        st.info(f"当前正在质检学生: **{student['secret_code']}**")
    
    # 使用标准的按题目阅卷UI组件
    GradingUI.display_grading_area_for_question_mode(
        question=selected_question,
        student=temp_student_obj,
        selected_paper=exam_paper,
        ocr_mode="local",  # 默认使用local
        grader_mode="local",  # 默认使用local
        user_id=user_id,
        image_url=image_url,
        key_prefix=key_prefix
    )

def display_quality_inspection_page():
    """
    显示质检审核页面主体内容
    """
    st.title("质检审核 - 对比分析")
    
    # 显示用户信息和登出按钮
    AuthUI.show_user_info_topbar()
    
    # 试卷选择
    exams_list = st.session_state.get('all_exams_list', [])
    selected_exam_id = GlobalUIComponents.create_global_exam_selector(
        exams=exams_list,
        label="请选择需要质检的试卷：",
        key="quality_inspection_paper_selector"
    )
    
    SessionManager.update_selected_paper(selected_exam_id)
    selected_paper = get_selected_paper(selected_exam_id)
    
    if not selected_paper:
        st.warning("请先选择试卷")
        return
    
    # 侧边栏筛选条件
    comparison_type, compare_flags, question_ids, secret_codes, selected_question = display_quality_inspection_sidebar(selected_paper)
    
    # 加载数据
    data_result = load_quality_inspection_data(
        exam_id=selected_paper.id,
        comparison_type=comparison_type,
        compare_flags=compare_flags,
        question_ids=question_ids,
        secret_codes=secret_codes
    )
    
    students_data = data_result.get("students_data", [])
    if not students_data:
        st.info("没有找到符合条件的数据")
        return
    
    # 显示导航和当前学生数据
    current_student = display_quality_inspection_navigation(data_result)
    
    if current_student and selected_question:
        # 获取当前用户ID
        user_id = auth_manager.get_current_user_id()
        
        # 显示质检内容
        display_quality_inspection_content(
            exam_paper=selected_paper,
            student=current_student,
            selected_question=selected_question,
            user_id=user_id
        )

# --- Main execution ---
display_quality_inspection_page()