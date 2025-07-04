"""
会话状态管理模块
负责管理Streamlit应用的会话状态
"""

import streamlit as st
import logging
from typing import Dict, Any
from pathlib import Path
import asyncio  # 新增: 支持并发任务运行
from functools import partial  # 新增: 为异步任务构造器提供 partial

from utils.backend_client import get_student_results as api_get_student_results
from utils.backend_client_async import async_list_exams, async_get_exam_detail  # 新增: 异步客户端

# 仅在本地离线模式下需要这些导入，可后续彻底删除
# from core.db.result_repo import get_ocr_results_for_student, DB_PATH

from core.ocr import RECOGNIZER_MAP
from core.graders import GRADER_MAP
from utils import load_exam_paper

logger = logging.getLogger(__name__)

class SessionManager:
    """会话状态管理类"""
    
    @staticmethod
    def initialize_unified_session_state(project_root: Path = None):
        """
        统一初始化会话状态，支持智慧阅卷和试卷录入两个模块
        
        Args:
            project_root: 项目根目录路径（智慧阅卷需要，试卷录入可选）
        """
        # 通用状态初始化
        if 'current_ocr_mode' not in st.session_state:
            st.session_state.current_ocr_mode = list(RECOGNIZER_MAP.keys())[0] if RECOGNIZER_MAP else None
        if 'current_grader_mode' not in st.session_state:
            st.session_state.current_grader_mode = list(GRADER_MAP.keys())[0] if GRADER_MAP else None
        if 'env_config_cache' not in st.session_state:
            st.session_state.env_config_cache = None
            
        # 智慧阅卷状态初始化
        if project_root:
            if 'exam_papers' not in st.session_state:
                st.session_state.exam_papers = SessionManager.load_available_papers(project_root / "data")
            if 'selected_paper_id' not in st.session_state:
                st.session_state.selected_paper_id = None
        
        # 确保 grading_states 总是存在
        if 'grading_states' not in st.session_state:
            st.session_state.grading_states = {}
            
        # 试卷录入状态初始化
        paper_input_keys = {
            'ocr_text_paper': "",
            'ocr_text_answer': "",
            'questions': [],
            'paper_image': None,
            'answer_image': None
        }
        for key, default_value in paper_input_keys.items():
            if key not in st.session_state:
                st.session_state[key] = default_value

    @staticmethod
    def get_question_state(question_id: int) -> Dict[str, Any]:
        """获取与特定问题ID关联的状态字典"""
        if 'grading_states' not in st.session_state:
            st.session_state.grading_states = {}
            
        if question_id not in st.session_state.grading_states:
            st.session_state.grading_states[question_id] = {
                "assigned_images": [],
                "grade_info": None,
                "error": None
            }
            st.session_state[f"edited_text_{question_id}"] = ""
        return st.session_state.grading_states[question_id]

    @staticmethod
    def _run_async_tasks(tasks):
        """在同步上下文中安全运行协程或协程工厂列表。

        支持两种元素形式：
        1) 已构造好的协程对象
        2) 零参数 Callable，返回协程对象（推荐）。

        对于第 2 种形式，协程的真正构造将延迟到事件循环内部，
        避免在无事件循环的线程中初始化 httpx.AsyncClient 等库时抛错。"""

        if not tasks:
            return []

        async def _gather_inner():
            coros = [t() if callable(t) else t for t in tasks]  # 延迟构造
            return await asyncio.gather(*coros)

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            # 若已有事件循环，另启新循环以避免冲突
            new_loop = asyncio.new_event_loop()
            try:
                return new_loop.run_until_complete(_gather_inner())
            finally:
                new_loop.close()
        else:
            return asyncio.run(_gather_inner())

    @staticmethod
    def load_available_papers(source: Path) -> Dict[str, Any]:
        """加载可用试卷：优先通过后端 API 获取，如失败则回退到本地 JSON 模板。"""
        papers: Dict[str, Any] = {}

        # 1. 尝试 HTTP API（并发版）
        try:
            # ① 并发获取试卷 ID 列表
            exam_infos = SessionManager._run_async_tasks([async_list_exams])[0]
            if exam_infos:
                # ② 并发获取每份试卷详情（使用 partial 构造零参可调用）
                detail_tasks = [partial(async_get_exam_detail, info["exam_id"]) for info in exam_infos]
                details = SessionManager._run_async_tasks(detail_tasks)
                from core.schemas import ExamPaper
                for paper_json in details:
                    papers[paper_json["id"]] = ExamPaper(**paper_json)
                if papers:
                    logger.info(f"从后端 API 并发加载了 {len(papers)} 套试卷模板")
                    return papers
        except Exception as e:
            logger.warning(f"通过 API 并发获取试卷列表失败: {e}")

        # 2. 回退到 JSON 文件夹（兼容离线模式）
        directory = source
        if directory.exists():
            sorted_files = sorted(directory.glob("*.json"), key=lambda f: f.name)
            for paper_file in sorted_files:
                paper = load_exam_paper(str(paper_file))
                if paper:
                    papers[paper.id] = paper
            if papers:
                logger.info(f"离线模式：从本地 JSON 加载了 {len(papers)} 套试卷模板")
        return papers

    @staticmethod
    def clear_grading_states():
        """清空阅卷状态"""
        st.session_state.grading_states = {}

    @staticmethod
    def update_ocr_mode(new_mode: str):
        """更新OCR模式"""
        if st.session_state.get('current_ocr_mode') != new_mode:
            st.session_state['current_ocr_mode'] = new_mode

    @staticmethod
    def update_grader_mode(new_mode: str):
        """更新阅卷模式"""
        if st.session_state.get('current_grader_mode') != new_mode:
            st.session_state['current_grader_mode'] = new_mode

    @staticmethod
    def update_selected_paper(new_paper_id: str):
        """更新选中的试卷"""
        current_paper_id = st.session_state.get('selected_paper_id')
        if new_paper_id != current_paper_id:
            previous_paper_id = current_paper_id
            st.session_state.selected_paper_id = new_paper_id
            # 只有在真正切换不同试卷时才清空状态
            if previous_paper_id is not None and previous_paper_id != new_paper_id:
                SessionManager.clear_grading_states()
                # 切换试卷时，清空学生相关状态
                if 'selected_student' in st.session_state:
                    del st.session_state['selected_student']
                if 'current_exam_id_for_students' in st.session_state:
                    del st.session_state['current_exam_id_for_students']
                if 'students_map' in st.session_state:
                    del st.session_state['students_map'] 
                if 'secret_code_map' in st.session_state:
                    del st.session_state['secret_code_map']
                logger.info(f"试卷从 {previous_paper_id} 切换到 {new_paper_id}，已清空相关状态")
            
            # 更新当前试卷ID到session state，供其他模块使用
            st.session_state.selected_exam_id = new_paper_id

    @staticmethod
    def get_cached_recognizer(mode: str, **kwargs):
        """获取OCR识别器实例，确保服务实例的复用"""
        from core.ocr.providers import LocalRecognizer, CloudAPIRecognizer, FastAPIRemoteRecognizer
        
        # OCR识别器映射表
        recognizer_classes = {
            "local": LocalRecognizer,
            "api": CloudAPIRecognizer,
            "remote": FastAPIRemoteRecognizer,
        }
        
        if mode not in recognizer_classes:
            raise ValueError(f"未知的OCR识别器模式: '{mode}'. 可用模式: {list(recognizer_classes.keys())}")
        
        recognizer_class = recognizer_classes[mode]
        
        # 本地模式：确保OCRService的复用
        if mode == "local":
            SessionManager.get_cached_ocr_service(**kwargs)
            return recognizer_class(**kwargs)
        else:
            # API/vLLM模式：缓存轻量级的客户端对象
            cache_key = f"ocr_recognizer_{mode}_{hash(str(sorted(kwargs.items())))}"
            if cache_key not in st.session_state:
                st.session_state[cache_key] = recognizer_class(**kwargs)
            return st.session_state[cache_key]

    @staticmethod
    def get_cached_ocr_service(**kwargs):
        """获取缓存的OCR服务实例（避免重复加载模型的关键）"""
        service_key = 'ocr_service_instance'
        
        if service_key not in st.session_state:
            from core.ocr.providers.local_service.service import OCRService
            st.session_state[service_key] = OCRService(**kwargs)
        else:
            service = st.session_state[service_key]
            # 检查服务状态，如果进程已死则重新创建
            if hasattr(service, '_process') and service._process and not service._process.is_alive():
                del st.session_state[service_key]
                return SessionManager.get_cached_ocr_service(**kwargs)
        
        return st.session_state[service_key]

    @staticmethod
    def clear_ocr_cache():
        """清空OCR相关缓存"""
        ocr_keys = [key for key in st.session_state.keys() if key.startswith('ocr_recognizer_')]
        service_key = 'ocr_service_instance'
        
        # 清理识别器缓存
        for key in ocr_keys:
            del st.session_state[key]
        
        # 清理OCR服务缓存
        if service_key in st.session_state:
            service = st.session_state[service_key]
            if hasattr(service, 'stop_service'):
                service.stop_service()
            del st.session_state[service_key] 

    @staticmethod
    def get_editable_ocr_text_key(student_id: int, question_id: int) -> str:
        """获取用于存储可编辑OCR文本的session_state键。"""
        return f"ocr_text_{student_id}_{question_id}"

    @staticmethod
    def get_score_key(student_id: int, question_id: int) -> str:
        """获取用于存储学生题目得分的session_state键。"""
        return f"score_input_{student_id}_{question_id}"

    @staticmethod
    def get_comment_key(student_id: int, question_id: int) -> str:
        """获取用于存储学生题目评分评论的session_state键。"""
        return f"comment_input_{student_id}_{question_id}"

    @staticmethod
    def load_student_results_to_state(exam_id: str, student_id: int):
        """将指定学生的 OCR 及阅卷结果批量写入 st.session_state。

        数据来源改为后端 `/results/{exam_id}/{student_id}` API，避免直接访问数据库。
        """

        try:
            results = api_get_student_results(exam_id, student_id)
        except Exception as e:
            logger.error(f"获取学生 {student_id} 结果失败: {e}")
            return

        for item in results:
            qid = item["question_id"]

            # OCR 文本
            text_key = SessionManager.get_editable_ocr_text_key(student_id, qid)
            if text_key not in st.session_state:
                st.session_state[text_key] = item.get("recognized_text")

            # 分数与评语
            score_key = SessionManager.get_score_key(student_id, qid)
            comment_key = SessionManager.get_comment_key(student_id, qid)

            if score_key not in st.session_state and item.get("score") is not None:
                st.session_state[score_key] = item["score"]
            if comment_key not in st.session_state and item.get("grader_comment") is not None:
                st.session_state[comment_key] = item["grader_comment"]

    @staticmethod
    def clear_student_specific_state(student_id_to_clear: int):
        """
        从会话状态中清除与特定学生相关的所有键值对。
        这在切换学生视图时非常重要，以防止数据显示错乱。
        """
        # 构建需要被清理的键的前缀模式
        key_patterns = [
            f"text_area_{student_id_to_clear}_",
            f"score_input_{student_id_to_clear}_",
            f"comment_input_{student_id_to_clear}_",
        ]
        
        # 找出所有匹配的键
        keys_to_delete = []
        for key in st.session_state.keys():
            for pattern in key_patterns:
                if str(key).startswith(pattern):
                    keys_to_delete.append(key)
                    break 
        
        # 从会话状态中删除
        for key in keys_to_delete:
            del st.session_state[key]
        
        logger.debug(f"Cleared {len(keys_to_delete)} session state keys for student {student_id_to_clear}.")