from __future__ import annotations

"""试卷录入页面专用 UI 组件。仅封装与录入相关的显示与交互。"""

import logging
from pathlib import Path
from typing import Optional, Tuple, Dict, List

import streamlit as st
from PIL import Image

from core.ocr import RECOGNIZER_MAP
from utils.session_manager import SessionManager
from utils.image_manager import ImageManager
from core.schemas import Question

from .base_components import BaseUIComponents, UIConfig

logger = logging.getLogger(__name__)


class PaperInputUIComponents(BaseUIComponents):
    """试卷与答案录入相关 UI 组件集合"""

    # ------------------------------------------------------------------
    # 侧边栏
    # ------------------------------------------------------------------
    def create_paper_input_sidebar(self) -> Tuple[str, bool, bool]:
        """录入侧边栏：OCR 模式 + 图片上传 + 两个识别按钮"""
        logo_path = self.project_root / "data" / "a4-3xbblue.png"
        if logo_path.exists():
            st.sidebar.image(str(logo_path), use_container_width=self.ui_config.logo_use_container_width)

        st.sidebar.title("操作面板")

        # OCR 模式选择
        ocr_mode = self._create_paper_input_ocr_config_section()

        # 图片上传与识别按钮
        req_paper_ocr, req_answer_ocr = self._create_image_selection_section()

        return ocr_mode, req_paper_ocr, req_answer_ocr

    # ------------------------------------------------------------------
    # 私有侧边栏片段
    # ------------------------------------------------------------------
    def _create_paper_input_ocr_config_section(self) -> str:
        st.sidebar.subheader("1. 配置识别模型")
        current_ocr_mode = st.session_state.get("current_ocr_mode")
        ocr_mode = st.sidebar.selectbox(
            "选择OCR识别器模式",
            options=list(RECOGNIZER_MAP.keys()),
            index=list(RECOGNIZER_MAP.keys()).index(current_ocr_mode) if current_ocr_mode in RECOGNIZER_MAP else 0,
        )
        SessionManager.update_ocr_mode(ocr_mode)
        return ocr_mode

    def _create_image_selection_section(self) -> Tuple[bool, bool]:
        st.sidebar.subheader("2. 上传试卷图片")

        uploaded_paper = st.sidebar.file_uploader(
            "选择试卷图片文件",
            type=["jpg", "jpeg", "png"],
            key="paper_upload",
            help="上传试卷图片进行OCR识别",
        )

        if uploaded_paper:
            original_image = Image.open(uploaded_paper)
            processed_image = ImageManager.preprocess_image(original_image)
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
            processed_answer_image = ImageManager.preprocess_image(original_answer_image)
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
    def display_exam_ocr_results(self):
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
                        height=self.ui_config.ocr_display_height,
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
                        height=self.ui_config.ocr_display_height,
                    )

    def display_question_editor(self):
        """题目编辑器：根据 OCR 结果手动修正或补充题目信息"""
        expander_expanded = len(st.session_state.questions) > 0
        with st.expander("题目编辑器", expanded=expander_expanded):
            st.markdown("请根据上方OCR识别结果，编辑并完善题目信息。**重要提醒：请确保题号与实际图片文件名中的数字一致！**")

            for i, q in enumerate(st.session_state.questions):
                with st.container():
                    st.markdown("---")
                    title_col, delete_col = st.columns([
                        self.ui_config.title_delete_ratio,
                        self.ui_config.delete_button_ratio,
                    ])
                    with title_col:
                        st.markdown(f"**题目 {i+1} (题号: {q['id']})**")
                    with delete_col:
                        if st.button("删除", key=f"delete_{i}", help="删除此题目", use_container_width=True):
                            st.session_state.questions.pop(i)
                            st.rerun()

                    # ---------------- 题目内容与答案 ---------------- #
                    content_col, settings_col = st.columns([
                        self.ui_config.question_editor_main_ratio,
                        self.ui_config.question_editor_settings_ratio,
                    ])
                    with content_col:
                        c_c1, c_c2 = st.columns([
                            self.ui_config.question_editor_content_ratio,
                            self.ui_config.question_editor_button_ratio,
                        ])
                        with c_c1:
                            q["content"] = st.text_area(
                                "题目内容",
                                value=q["content"],
                                key=f"content_{i}",
                                height=self.ui_config.question_content_height,
                            )
                        with c_c2:
                            st.write(" ")
                            st.write(" ")
                            if st.button("填充", key=f"fill_content_{i}"):
                                q["content"] = st.session_state.ocr_text_paper
                                st.rerun()

                        a_c1, a_c2 = st.columns([
                            self.ui_config.question_editor_content_ratio,
                            self.ui_config.question_editor_button_ratio,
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
                            height=self.ui_config.explanation_height,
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
                        coord_cols = st.columns(self.ui_config.coordinate_columns)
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
                if st.button("添加题目", use_container_width=True):
                    existing_ids = [q["id"] for q in st.session_state.questions]
                    if new_question_id in existing_ids:
                        st.error(f"题号 {new_question_id} 已存在，请选择其他题号！")
                    else:
                        st.session_state.questions.append(
                            {
                                "id": new_question_id,
                                "content": "",
                                "standard_answer": "",
                                "score": 5.0,
                                "explanation": "",
                                "question_type": "fill_blank",
                                "num_blanks": 1,
                                "crop_coordinates": {"x": 100, "y": 150, "width": 200, "height": 80},
                            }
                        )
                        st.session_state.new_question_id = new_question_id + 1
                        st.rerun()

            if st.session_state.questions:
                existing_ids = sorted(q["id"] for q in st.session_state.questions)
                st.info(f"当前已使用的题号: {', '.join(map(str, existing_ids))}")

    # ------------------------------------------------------------------
    # 保存试卷表单
    # ------------------------------------------------------------------
    def display_save_form(self):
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