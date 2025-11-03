from __future__ import annotations

"""试卷录入页面专用 UI 组件。仅封装与录入相关的显示与交互。"""

import logging
from typing import Tuple

import streamlit as st
from PIL import Image

from services.session_service import SessionManager
from utils.image_utils import preprocess_image

from .base_components import BaseUIComponents

logger = logging.getLogger(__name__)


class PaperInputUIComponents(BaseUIComponents):
    """试卷与答案录入相关 UI 组件集合"""

    # ------------------------------------------------------------------
    # 侧边栏
    # ------------------------------------------------------------------
    @staticmethod
    def create_paper_input_sidebar() -> Tuple[str, bool, bool]:
        """录入侧边栏：工作模式 + OCR 模式 + 图片上传 + 两个识别按钮"""

        st.sidebar.title("操作面板")

        # 工作模式选择
        work_mode = PaperInputUIComponents._create_work_mode_selection()
        
        # 根据工作模式显示不同的界面
        if work_mode == "补充答案":
            return PaperInputUIComponents._create_answer_supplement_sidebar()
        else:
            # 原有的新建试卷模式
            # OCR 模式选择
            ocr_mode = PaperInputUIComponents._create_paper_input_ocr_config_section()

            # 图片上传与识别按钮
            req_paper_ocr, req_answer_ocr = PaperInputUIComponents._create_image_selection_section()

            return ocr_mode, req_paper_ocr, req_answer_ocr

    # ------------------------------------------------------------------
    # 私有侧边栏片段
    # ------------------------------------------------------------------
    @staticmethod
    def _create_work_mode_selection() -> str:
        """创建工作模式选择组件"""
        st.sidebar.subheader("0. 选择工作模式")
        
        work_mode = st.sidebar.radio(
            "工作模式",
            ["新建试卷", "补充答案"],
            index=0,  # 默认选择新建试卷
            help="新建试卷：创建全新试卷模板；补充答案：为已有试卷补充标准答案"
        )
        
        # 将工作模式保存到session state
        st.session_state.work_mode = work_mode
        return work_mode

    @staticmethod
    def _create_answer_supplement_sidebar() -> Tuple[str, bool, bool]:
        """补充答案模式的侧边栏"""
        from services.exam_service import ExamService
        
        # 1. 试卷选择
        st.sidebar.subheader("1. 选择试卷")
        try:
            exams = ExamService.list_exams()
            if not exams:
                st.sidebar.warning("暂无可用试卷，请先创建试卷模板")
                return "remote", False, False
            
            exam_options = {f"{exam['name']} ({exam['exam_id']})": exam['exam_id'] for exam in exams}
            selected_exam_display = st.sidebar.selectbox(
                "选择要补充答案的试卷",
                options=list(exam_options.keys()),
                help="选择需要补充标准答案的试卷"
            )
            
            if selected_exam_display:
                selected_exam_id = exam_options[selected_exam_display]
                st.session_state.selected_exam_for_answer = selected_exam_id
                
                # 加载试卷详情
                exam_detail = ExamService.get_exam_detail(selected_exam_id)
                st.session_state.exam_for_answer_supplement = exam_detail
                
                # 显示试卷信息
                st.sidebar.success(f"已选择试卷：{exam_detail['name']}")
                questions_with_answers = sum(1 for q in exam_detail['questions'] if q.get('standard_answer'))
                total_questions = len(exam_detail['questions'])
                st.sidebar.info(f"答案完成度：{questions_with_answers}/{total_questions}")
        except Exception as e:
            st.sidebar.error(f"加载试卷列表失败：{e}")
            return "remote", False, False
        
        # 2. OCR模式选择（简化版）
        st.sidebar.subheader("2. 配置识别模型")
        available_modes = SessionManager.get_available_modes()
        ocr_modes = available_modes.get("ocr_modes", [])
        current_ocr_mode = st.session_state.get("current_ocr_mode", "remote")
        
        ocr_mode = st.sidebar.selectbox(
            "选择OCR识别器模式",
            options=ocr_modes,
            index=ocr_modes.index(current_ocr_mode) if current_ocr_mode in ocr_modes else 0,
        )
        SessionManager.update_ocr_mode(ocr_mode)
        
        # 3. 答案图片上传
        st.sidebar.subheader("3. 上传答案图片")
        uploaded_answer = st.sidebar.file_uploader(
            "选择答案图片文件",
            type=["jpg", "jpeg", "png"],
            key="answer_supplement_upload",
            help="上传包含标准答案的图片进行OCR识别",
        )
        
        if uploaded_answer:
            original_image = Image.open(uploaded_answer)
            processed_image = preprocess_image(original_image)
            if processed_image:
                st.session_state.answer_supplement_image = processed_image
                st.sidebar.success("答案图片已上传并预处理完成")
            else:
                st.sidebar.error("图片预处理失败")
                st.session_state.answer_supplement_image = None
        else:
            st.session_state.answer_supplement_image = None
        
        request_answer_ocr = st.sidebar.button(
            "识别答案文字",
            key="btn_answer_supplement_ocr",
            disabled=not st.session_state.get("answer_supplement_image"),
            use_container_width=True,
        )
        
        return ocr_mode, False, request_answer_ocr

    @staticmethod
    def _create_paper_input_ocr_config_section() -> str:
        st.sidebar.subheader("1. 配置识别模型")
        current_ocr_mode = st.session_state.get("current_ocr_mode")

        # 从 SessionManager 获取可用模式
        available_modes = SessionManager.get_available_modes()
        ocr_modes = available_modes.get("ocr_modes", [])

        ocr_mode = st.sidebar.selectbox(
            "选择OCR识别器模式",
            options=ocr_modes,
            index=ocr_modes.index(current_ocr_mode) if current_ocr_mode in ocr_modes else 0,
        )
        SessionManager.update_ocr_mode(ocr_mode)
        return ocr_mode

    @staticmethod
    def _create_image_selection_section() -> Tuple[bool, bool]:
        st.sidebar.subheader("2. 上传试卷图片")

        uploaded_paper = st.sidebar.file_uploader(
            "选择试卷图片文件",
            type=["jpg", "jpeg", "png"],
            key="paper_upload",
            help="上传试卷图片进行OCR识别",
        )

        if uploaded_paper:
            original_image = Image.open(uploaded_paper)
            processed_image = preprocess_image(original_image)
            if processed_image:
                st.session_state.paper_image = processed_image
                st.sidebar.success("试卷图片已上传并预处理完成")
            else:
                st.sidebar.error("图片预处理失败")
                st.session_state.paper_image = None
        else:
            st.session_state.paper_image = None

        request_paper_ocr = st.sidebar.button(
            "识别试卷文字",
            key="btn_paper_ocr",
            disabled=not st.session_state.paper_image,
            use_container_width=True,
        )

        st.sidebar.subheader("3. 上传答案图片")
        st.sidebar.info("如果标准答案在另一张图片上，请在此处上传。")
        uploaded_answer = st.sidebar.file_uploader(
            "上传答案图片", type=["jpg", "jpeg", "png"], key="answer_upload"
        )
        if uploaded_answer:
            original_answer_image = Image.open(uploaded_answer)
            processed_answer_image = preprocess_image(original_answer_image)
            if processed_answer_image:
                st.session_state.answer_image = processed_answer_image
            else:
                st.sidebar.error("答案图片预处理失败")
                st.session_state.answer_image = None

        request_answer_ocr = st.sidebar.button(
            "识别答案文字",
            key="btn_answer_ocr",
            disabled=not st.session_state.answer_image,
            use_container_width=True,
        )

        return request_paper_ocr, request_answer_ocr

    # ------------------------------------------------------------------
    # 主区域
    # ------------------------------------------------------------------
    @staticmethod
    def display_exam_ocr_results():
        if st.session_state.paper_image or st.session_state.answer_image:
            st.subheader("OCR识别结果")
            col1, col2 = st.columns(2)
            with col1:
                if st.session_state.paper_image:
                    st.image(
                        st.session_state.paper_image,
                        caption="试卷图片预览",
                        use_container_width=True,
                    )
                    st.text_area(
                        "识别出的题目内容",
                        value=st.session_state.ocr_text_paper,
                        height=st.session_state.ui_config.ocr_display_height,
                    )
            with col2:
                if st.session_state.answer_image:
                    st.image(
                        st.session_state.answer_image,
                        caption="答案图片预览",
                        use_container_width=True,
                    )
                    st.text_area(
                        "识别出的答案/解析",
                        value=st.session_state.ocr_text_answer,
                        height=st.session_state.ui_config.ocr_display_height,
                    )

    @staticmethod
    def display_question_editor():
        """题目编辑器：根据 OCR 结果手动修正或补充题目信息"""
        expander_expanded = len(st.session_state.questions) > 0
        with st.expander("题目编辑器", expanded=expander_expanded):
            st.markdown("请根据上方OCR识别结果，编辑并完善题目信息。**重要提醒：请确保题号与实际图片文件名中的数字一致！**")

            for i, q in enumerate(st.session_state.questions):
                with st.container():
                    st.markdown("---")
                    title_col, delete_col = st.columns([
                        st.session_state.ui_config.title_delete_ratio,
                        st.session_state.ui_config.delete_button_ratio,
                    ])
                    with title_col:
                        st.markdown(f"**题目 {i+1} (题号: {q['id']})**")
                    with delete_col:
                        if st.button("删除", key=f"delete_{i}", help="删除此题目", use_container_width=True):
                            st.session_state.questions.pop(i)
                            st.rerun()

                    # ---------------- 题目内容与答案 ---------------- #
                    content_col, settings_col = st.columns([
                        st.session_state.ui_config.question_editor_main_ratio,
                        st.session_state.ui_config.question_editor_settings_ratio,
                    ])
                    with content_col:
                        c_c1, c_c2 = st.columns([
                            st.session_state.ui_config.question_editor_content_ratio,
                            st.session_state.ui_config.question_editor_button_ratio,
                        ])
                        with c_c1:
                            q["content"] = st.text_area(
                                "题目内容",
                                value=q["content"],
                                key=f"content_{i}",
                                height=st.session_state.ui_config.question_content_height,
                            )
                        with c_c2:
                            st.write(" ")
                            st.write(" ")
                            if st.button("填充", key=f"fill_content_{i}"):
                                q["content"] = st.session_state.ocr_text_paper
                                st.rerun()

                        a_c1, a_c2 = st.columns([
                            st.session_state.ui_config.question_editor_content_ratio,
                            st.session_state.ui_config.question_editor_button_ratio,
                        ])
                        with a_c1:
                            q["standard_answer"] = st.text_input(
                                "标准答案", value=q["standard_answer"], key=f"answer_{i}"
                            )
                        with a_c2:
                            if st.button("填充", key=f"fill_answer_{i}"):
                                q["standard_answer"] = st.session_state.ocr_text_answer
                                st.rerun()

                        q["explanation"] = st.text_area(
                            "评分解析（主观题）",
                            value=q["explanation"],
                            key=f"explanation_{i}",
                            height=st.session_state.ui_config.explanation_height,
                        )

                    with settings_col:
                        q["id"] = st.number_input(
                            "题号 (必须与图片文件名一致！)",
                            value=int(q["id"]),
                            min_value=1,
                            step=1,
                            key=f"question_id_{i}",
                            help="此题号必须与答题图片文件名中的数字一致，如题号13对应 密号_13.jpg",
                        )
                        q["score"] = st.number_input(
                            "分值",
                            value=float(q["score"]),
                            min_value=0.0,
                            step=0.5,
                            key=f"score_{i}",
                        )
                        q["question_type"] = st.selectbox(
                            "题目类型",
                            ["fill_blank", "subjective"],
                            format_func=lambda x: "填空题" if x == "fill_blank" else "主观题",
                            index=["fill_blank", "subjective"].index(q.get("question_type", "fill_blank")),
                            key=f"type_{i}",
                        )
                        q["num_blanks"] = st.number_input(
                            "题目空数",
                            value=int(q.get("num_blanks", 1)),
                            min_value=1,
                            step=1,
                            key=f"num_blanks_{i}",
                        )

                    with st.expander("设置答题卡坐标"):
                        st.info("此坐标用于在学生答题卡上定位并裁剪本题的作答区域，是准确阅卷的关键。")
                        coord_cols = st.columns(st.session_state.ui_config.coordinate_columns)
                        q["crop_coordinates"]["x"] = coord_cols[0].number_input("X", value=q["crop_coordinates"]["x"], key=f"x_{i}")
                        q["crop_coordinates"]["y"] = coord_cols[1].number_input("Y", value=q["crop_coordinates"]["y"], key=f"y_{i}")
                        q["crop_coordinates"]["width"] = coord_cols[2].number_input("宽度", value=q["crop_coordinates"]["width"], key=f"w_{i}")
                        q["crop_coordinates"]["height"] = coord_cols[3].number_input("高度", value=q["crop_coordinates"]["height"], key=f"h_{i}")

            # ---------------- 新增题目 ---------------- #
            st.markdown("---")
            st.subheader("添加新题目")
            col1, col2 = st.columns([3, 1])
            with col1:
                if "new_question_id" not in st.session_state:
                    existing_ids = [q["id"] for q in st.session_state.questions]
                    st.session_state.new_question_id = max(existing_ids, default=0) + 1

                new_question_id = st.number_input(
                    "新题目题号 (与图片文件名对应)",
                    value=st.session_state.new_question_id,
                    min_value=1,
                    step=1,
                    key="new_question_id_input",
                    help="例如：题号13将对应图片文件 密号_13.jpg",
                )
                st.session_state.new_question_id = new_question_id
            with col2:
                st.write(" ")
                if st.button("➕ 添加新题目", help="在列表末尾添加一个新题目", use_container_width=True):
                    SessionManager.add_new_question(new_question_id)
                    st.session_state.new_question_id += 1 # 自动递增
                    st.rerun()

            if st.session_state.questions:
                existing_ids = sorted(q["id"] for q in st.session_state.questions)
                st.info(f"当前已使用的题号: {', '.join(map(str, existing_ids))}")

    # ------------------------------------------------------------------
    # 保存试卷表单
    # ------------------------------------------------------------------
    @staticmethod
    def display_save_form():
        with st.form("save_paper_form"):
            st.subheader("保存试卷模板")
            st.info("点击下方按钮，将把当前编辑的所有题目保存为一套完整的试卷模板。")

            col1, col2 = st.columns(2)
            paper_name = col1.text_input("试卷名称", key="paper_name", placeholder="例如：2024成人高考-高数2")
            paper_id = col2.text_input("试卷ID", key="paper_id", placeholder="例如：Z13GS2")

            paper_description = st.text_input("试卷描述（可选）", key="paper_description")
            img_root_path = st.text_input("图片根目录（可选）", key="img_root_path", placeholder="例如: /data/lzx/Z13GS2")

            submitted = st.form_submit_button("保存试卷模板", use_container_width=True)
            if submitted:
                return {
                    "paper_name": paper_name,
                    "paper_id": paper_id,
                    "paper_description": paper_description,
                    "img_root_path": img_root_path,
                }
        return None