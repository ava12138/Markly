"""
会话状态管理模块
负责管理Streamlit应用的会话状态
"""

import streamlit as st
import logging
from typing import Dict, Any
from pathlib import Path

from core.ocr import RECOGNIZER_MAP
from core.graders import GRADER_MAP
from utils import load_exam_paper

logger = logging.getLogger(__name__)

class SessionManager:
    """会话状态管理类"""
    
    @staticmethod
    def initialize_session_state(project_root: Path):
        """
        初始化会话状态
        
        Args:
            project_root: 项目根目录路径
        """
        if 'exam_papers' not in st.session_state:
            st.session_state.exam_papers = SessionManager.load_available_papers(project_root / "data")
        if 'selected_paper_id' not in st.session_state:
            st.session_state.selected_paper_id = None
        if 'grading_states' not in st.session_state:
            st.session_state.grading_states = {}
        if 'current_ocr_mode' not in st.session_state:
            st.session_state.current_ocr_mode = list(RECOGNIZER_MAP.keys())[0] if RECOGNIZER_MAP else None
        if 'current_grader_mode' not in st.session_state:
            st.session_state.current_grader_mode = list(GRADER_MAP.keys())[0] if GRADER_MAP else None
        # 缓存环境配置状态，避免重复检查
        if 'env_config_cache' not in st.session_state:
            st.session_state.env_config_cache = None

    @staticmethod
    def get_question_state(question_id: int) -> Dict[str, Any]:
        """
        获取与特定问题ID关联的状态字典
        
        Args:
            question_id: 问题ID
            
        Returns:
            dict: 问题状态字典
        """
        if question_id not in st.session_state.grading_states:
            st.session_state.grading_states[question_id] = {
                "assigned_images": [],
                "grade_info": None,
                "error": None
            }
            # 将每个问题的可编辑文本初始化到 session_state 中
            st.session_state[f"edited_text_{question_id}"] = ""
        return st.session_state.grading_states[question_id]

    @staticmethod
    def load_available_papers(directory: Path) -> Dict[str, Any]:
        """
        加载可用的试卷
        
        Args:
            directory: 试卷目录路径
            
        Returns:
            dict: 试卷字典
        """
        papers = {}
        if directory.exists():
            sorted_files = sorted(directory.glob("*.json"), key=lambda f: f.name)
            for paper_file in sorted_files:
                paper = load_exam_paper(str(paper_file))
                if paper: 
                    papers[paper.id] = paper
        return papers

    @staticmethod
    def clear_grading_states():
        """清空阅卷状态"""
        st.session_state.grading_states = {}
        logger.info("已清空所有阅卷状态")

    @staticmethod
    def update_ocr_mode(new_mode: str):
        """
        更新OCR模式
        
        Args:
            new_mode: 新的OCR模式
        """
        current_mode = st.session_state.get('current_ocr_mode')
        if current_mode != new_mode:
            st.session_state['current_ocr_mode'] = new_mode
            logger.info(f"OCR模式已切换至: {new_mode}")

    @staticmethod
    def update_grader_mode(new_mode: str):
        """
        更新阅卷模式
        
        Args:
            new_mode: 新的阅卷模式
        """
        current_mode = st.session_state.get('current_grader_mode')
        if current_mode != new_mode:
            st.session_state['current_grader_mode'] = new_mode
            logger.info(f"阅卷模式已切换至: {new_mode}")

    @staticmethod
    def update_selected_paper(new_paper_id: str):
        """
        更新选中的试卷
        
        Args:
            new_paper_id: 新的试卷ID
        """
        current_paper_id = st.session_state.get('selected_paper_id')
        if new_paper_id != current_paper_id:
            logger.info(f"试卷已切换至: {new_paper_id}")
            previous_paper_id = current_paper_id
            st.session_state.selected_paper_id = new_paper_id
            # 只有在真正切换不同试卷时才清空状态（而不是页面刷新或初次选择）
            if previous_paper_id is not None and previous_paper_id != new_paper_id:
                SessionManager.clear_grading_states()
                logger.info(f"试卷从 {previous_paper_id} 切换到 {new_paper_id}，已清空之前的阅卷状态") 