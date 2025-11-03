"""
会话状态管理模块
负责管理Streamlit应用的会话状态
"""

import streamlit as st
import logging
from typing import Dict, Any, Optional
from pathlib import Path

from services.result_service import ResultService
from services.api_client import api_client
from utils.file_utils import load_exam_paper
from schemas import UIConfig 
from services.config_service import ConfigManager as CfgManager
from services.exam_service import ExamService


logger = logging.getLogger(__name__)

class SessionManager:
    """会话状态管理类

    注意：从 2025-07 起，统一在 `initialize_base_session_state(project_root)` 中
    初始化并缓存 ConfigManager，避免各页面重复实例化。"""
    
    @staticmethod
    def initialize_base_session_state(project_root: Optional[Path] = None):
        """
        初始化所有页面通用的 SessionState 字段。

        Args:
            project_root: 项目根目录 `Path`。若为 ``None``，则默认使用当前工作目录。
        """
        from pathlib import Path as _Path  # 延迟导入以降低启动开销

        # -------- ConfigManager --------
        if 'config_manager' not in st.session_state:
            pr = project_root or _Path.cwd()
            st.session_state.config_manager = CfgManager(pr)

        # -------- UIConfig --------
        if 'ui_config' not in st.session_state:
            st.session_state.ui_config = UIConfig.from_env()
        if 'user' not in st.session_state:
            st.session_state.user = None
        # 学生密号 ↔ 学生ID 映射
        if 'student_id_map' not in st.session_state:
            st.session_state.student_id_map = SessionManager.load_student_id_map()
        if 'student_code_map' not in st.session_state:
            st.session_state.student_code_map = SessionManager.load_student_code_map()
        # 通用缓存
        if 'student_cache' not in st.session_state:
            st.session_state.student_cache = {}
        if 'env_config_cache' not in st.session_state:
            st.session_state.env_config_cache = None
        # -------- 默认 OCR / Grader 模式（remote 优先） --------
        # 由于 utils 层禁止直接依赖 core，这里只设置占位 None；
        # 页面层若检测到 None，应按 ['remote', 'api', 'local'] 规则设定默认值。
        if 'current_ocr_mode' not in st.session_state:
            st.session_state.current_ocr_mode = None
        if 'current_grader_mode' not in st.session_state:
            st.session_state.current_grader_mode = None

    @staticmethod
    def get_available_modes() -> Dict[str, list[str]]:
        """
        获取可用的OCR和Grader模式，带会话缓存。
        """
        if 'available_modes' not in st.session_state:
            try:
                st.session_state.available_modes = api_client.get_available_modes()
            except Exception as e:
                logger.error(f"获取可用模式失败: {e}")
                # 在API失败时提供一个安全的回退值
                st.session_state.available_modes = {
                    "ocr_modes": ["remote", "api", "local"],
                    "grader_modes": ["remote", "api", "local"]
                }
        return st.session_state.available_modes

    @staticmethod
    def load_student_id_map():
        """
        加载学生密号到ID的映射（可从API或本地加载，示例返回空字典）。
        """
        try:
            students = api_client.list_students()
            return {stu['secret_code']: stu['id'] for stu in students}
        except Exception:
            return {}

    @staticmethod
    def load_student_code_map():
        """
        加载学生ID到密号的映射（可从API或本地加载，示例返回空字典）。
        """
        try:
            students = api_client.list_students()
            return {stu['id']: stu['secret_code'] for stu in students}
        except Exception:
            return {}

    @staticmethod
    def initialize_grading_page_state(project_root: Path):
        """
        初始化阅卷页面专属字段。
        """
        # 统一加载所有考试信息列表，供全局选择器使用
        if 'all_exams_list' not in st.session_state:
            try:
                st.session_state.all_exams_list = ExamService.list_exams()
            except Exception as e:
                logger.error(f"初始化加载试卷列表失败: {e}")
                st.session_state.all_exams_list = []

        # 注意：current_ocr_mode 和 current_grader_mode 的初始化已移至页面
        if 'exam_papers' not in st.session_state:
            st.session_state.exam_papers = SessionManager.load_available_papers(project_root / "data")
        if 'selected_paper_id' not in st.session_state:
            st.session_state.selected_paper_id = None
        if 'grading_states' not in st.session_state:
            st.session_state.grading_states = {}
        # 阅卷页面
        if "selected_student" not in st.session_state:
            st.session_state.selected_student = None
        if "students_map" not in st.session_state:
            st.session_state.students_map = {}
        if "secret_code_map" not in st.session_state:
            st.session_state.secret_code_map = {}
        if "current_exam_id_for_students" not in st.session_state:
            st.session_state.current_exam_id_for_students = None
        
        # “按学生阅卷”模式专属状态
        if 'current_student_id' not in st.session_state:
            st.session_state.current_student_id = None
        
        # “按题目阅卷”模式专属状态
        if 'grading_by_question_mode' not in st.session_state:
            st.session_state.grading_by_question_mode = {
                "current_exam_id": None, # 记录当前选择的试卷
                "current_question_id": None, # 记录当前选择的题目
                "current_page_num": 1,
                "total_pages": 0,
                "current_answer_index": 0,
                "answers_data": [],
                "pagination_info": None,
                
                # 新增：用于精确追踪当前加载的数据属于哪个试卷/题目
                "current_exam_id_loaded_for": None,
                "current_question_id_loaded_for": None,
            }
        
    @staticmethod
    def initialize_paper_input_page_state():
        """
        初始化试卷录入页面专属字段。
        """
        paper_input_keys = {
            'ocr_text_paper': "",
            'ocr_text_answer': "",
            'questions': [],
            'paper_image': None,
            'answer_image': None,
            # 新增：工作模式相关状态
            'work_mode': "新建试卷",  # "新建试卷" 或 "补充答案"
            'selected_exam_for_supplement': None,  # 补充答案模式下选择的试卷
            'supplement_answers': {},  # 补充答案模式下的答案缓存 {question_id: answer_text}
            'supplement_ocr_results': {},  # 补充答案模式下的OCR结果缓存 {question_id: ocr_text}
            'supplement_answer_images': {},  # 补充答案模式下的答案图片缓存 {question_id: image}
        }
        for key, default_value in paper_input_keys.items():
            if key not in st.session_state:
                st.session_state[key] = default_value

    @staticmethod
    def reset_paper_input_state():
        """
        重置试卷录入页面的所有状态变量到初始值。
        用于保存试卷后清理状态，准备下一次录入。
        """
        paper_input_keys = {
            'ocr_text_paper': "",
            'ocr_text_answer': "",
            'questions': [],
            'paper_image': None,
            'answer_image': None,
            'work_mode': "新建试卷",
            'selected_exam_for_supplement': None,
            'supplement_answers': {},
            'supplement_ocr_results': {},
            'supplement_answer_images': {},
        }
        
        for key, default_value in paper_input_keys.items():
            if key in st.session_state:
                st.session_state[key] = default_value
        
        logger.info("试卷录入页面状态已重置")

    @staticmethod
    def get_supplement_answer_key(question_id: int) -> str:
        """
        获取补充答案模式下指定题目的答案缓存键
        
        Args:
            question_id: 题目ID
            
        Returns:
            会话状态中的答案缓存键
        """
        return f"supplement_answer_{question_id}"

    @staticmethod
    def get_supplement_ocr_key(question_id: int) -> str:
        """
        获取补充答案模式下指定题目的OCR结果缓存键
        
        Args:
            question_id: 题目ID
            
        Returns:
            会话状态中的OCR结果缓存键
        """
        return f"supplement_ocr_{question_id}"

    @staticmethod
    def clear_supplement_cache():
        """
        清除补充答案模式的所有缓存
        """
        keys_to_clear = [
            'supplement_answers',
            'supplement_ocr_results', 
            'supplement_answer_images',
            'selected_exam_for_supplement'
        ]
        for key in keys_to_clear:
            if key in st.session_state:
                st.session_state[key] = {} if key != 'selected_exam_for_supplement' else None

    @staticmethod
    def update_supplement_answer(question_id: int, answer: str):
        """
        更新补充答案模式下指定题目的答案
        
        Args:
            question_id: 题目ID
            answer: 答案内容
        """
        if 'supplement_answers' not in st.session_state:
            st.session_state.supplement_answers = {}
        st.session_state.supplement_answers[question_id] = answer

    @staticmethod
    def get_supplement_answer(question_id: int) -> str:
        """
        获取补充答案模式下指定题目的答案文本
        
        Args:
            question_id: 题目ID
            
        Returns:
            答案文本，如果不存在则返回空字符串
        """
        key = SessionManager.get_supplement_answer_key(question_id)
        return st.session_state.get(key, "")

    @staticmethod
    def add_new_question(question_id: int):
        """
        添加新题目到当前试卷的题目列表中
        
        Args:
            question_id: 新题目的ID（题号）
        """
        if 'questions' not in st.session_state:
            st.session_state.questions = []
        
        # 检查题目ID是否已存在
        existing_ids = [q["id"] for q in st.session_state.questions]
        if question_id in existing_ids:
            logger.warning(f"题目ID {question_id} 已存在，跳过添加")
            return
        
        # 创建新题目的默认结构
        new_question = {
            "id": question_id,
            "content": "",
            "standard_answer": "",
            "explanation": "",
            "score": 7.0,
            "question_type": "fill_blank",
            "num_blanks": 1,
            "crop_coordinates": {
                "x": 0,
                "y": 0,
                "width": 100,
                "height": 100
            }
        }
        
        st.session_state.questions.append(new_question)
        logger.info(f"成功添加新题目，题号: {question_id}")

    @staticmethod
    def initialize_user_management_page_state():
        """
        初始化用户管理页面专属字段。
        注意：不在此处预加载用户列表，因为此时用户可能还未认证。
        用户列表将在认证成功后按需加载。
        """
        if 'user_list' not in st.session_state:
            # 初始化为空列表，避免在未认证状态下调用API
            st.session_state.user_list = []

    @staticmethod
    def initialize_dashboard_page_state():
        """
        初始化Dashboard页面专属字段，统一管理所有dashboard相关状态。
        """
        dashboard_keys = {
            # 基础状态
            'dashboard_refresh_counter': 0,
            'dashboard_auto_refresh': False,
            'dashboard_refresh_interval': 30,
            'dashboard_selected_exam': None,
            'dashboard_last_update': None,
            'dashboard_stats_cache': None,
            'dashboard_activity_cache': None,
            
            
            # 批量操作模式选择
            'dashboard_ocr_mode': None,
            'dashboard_grader_mode': None,
            
            # 错误和状态消息
            'dashboard_error_message': None,
            'dashboard_success_message': None,
            'dashboard_warning_message': None,
            
            # 活动和统计显示设置
            'activity_limit': 20,
            'stats_auto_refresh': True,
            'detailed_view_enabled': False,
        }
        
        for key, default_value in dashboard_keys.items():
            if key not in st.session_state:
                st.session_state[key] = default_value

    @staticmethod
    def get_student_info_cached(student_id: int) -> Dict[str, Any]:
        """
        获取学生信息，优先使用会话缓存。
        如果缓存中没有，则通过API获取并存入缓存。
        """
        if student_id not in st.session_state.student_cache:
            try:
                logger.debug(f"缓存未命中，正在通过API获取学生 {student_id} 的信息...")
                info = api_client.get_student_info(student_id)
                st.session_state.student_cache[student_id] = info
            except Exception as e:
                logger.error(f"通过API获取学生 {student_id} 信息失败: {e}", exc_info=True)
                # 缓存失败结果，避免在同一会话中反复尝试失败的API调用
                st.session_state.student_cache[student_id] = {
                    "id": student_id,
                    "secret_code": f"加载失败 (ID: {student_id})",
                    "error": str(e)
                }
        return st.session_state.student_cache[student_id]

    @staticmethod
    def get_exam_name(exam_id: str) -> str:
        """
        获取考试名称，优先使用会话缓存。
        如果缓存中没有，则通过API获取并存入缓存。
        """
        if 'exam_cache' not in st.session_state:
            st.session_state.exam_cache = {}
            
        if exam_id not in st.session_state.exam_cache:
            try:
                logger.debug(f"缓存未命中，正在通过API获取考试 {exam_id} 的信息...")
                info = api_client.get_exam_info(exam_id)
                st.session_state.exam_cache[exam_id] = info
            except Exception as e:
                logger.error(f"通过API获取考试 {exam_id} 信息失败: {e}", exc_info=True)
                # 缓存失败结果，避免在同一会话中反复尝试失败的API调用
                st.session_state.exam_cache[exam_id] = {
                    "name": f"加载失败 (ID: {exam_id})",
                    "error": str(e)
                }
        return st.session_state.exam_cache[exam_id].get("name", exam_id)

    @staticmethod
    def get_student_code(student_id: int) -> str:
        """
        获取学生密号，优先使用会话缓存。
        如果缓存中没有，则通过API获取并存入缓存。
        """
        student_info = SessionManager.get_student_info_cached(student_id)
        return student_info.get("secret_code", str(student_id))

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
    def get_and_cache_single_result(
        exam_id: str, student_id: int, question_id: int, key_prefix: str = ""
    ) -> Dict[str, Any]:
        """
        获取单个结果，优先从会话缓存中读取，否则通过API获取并存入缓存。
        这是一个核心的优化，避免对同一个结果的重复API调用。
        """
        text_key = SessionManager.get_editable_ocr_text_key(student_id, question_id, key_prefix)
        score_key = SessionManager.get_score_key(student_id, question_id, key_prefix)
        comment_key = SessionManager.get_comment_key(student_id, question_id, key_prefix)
        
        # 检查是否所有相关数据都已在缓存中
        if (text_key in st.session_state and 
            score_key in st.session_state and 
            comment_key in st.session_state):
            return {
                "recognized_text": st.session_state.get(text_key),
                "score": st.session_state.get(score_key),
                "grader_comment": st.session_state.get(comment_key),
            }

        # 如果缓存未命中，则从API获取
        logger.info(f"缓存未命中，为学生 {student_id} - 题目 {question_id} 执行API调用获取结果。")
        try:
            # 注意：这里我们不使用 ResultService，而是直接调用 api_client
            # 因为 SessionManager 位于 services 层之下，调用 services 层会造成循环依赖
            result = api_client.get_single_result_by_ids(exam_id, student_id, question_id)
            
            # 填充缓存
            text = result.get("recognized_text", "")
            st.session_state[text_key] = text
            st.session_state[f"pristine_{text_key}"] = text
            st.session_state[score_key] = result.get("score")
            st.session_state[comment_key] = result.get("grader_comment")
            # 统一使用 image_url 键，避免与旧 img_url 不一致
            st.session_state[f"image_url_{student_id}_{question_id}"] = result.get("image_url")
            
            return result
        except Exception as e:
            # 如果API调用失败（例如404 Not Found），则缓存空值以防止重试
            logger.warning(f"获取学生 {student_id} 题目 {question_id} 的结果失败: {e}。将缓存空值。")
            st.session_state[text_key] = ""
            st.session_state[f"pristine_{text_key}"] = ""
            st.session_state[score_key] = None
            st.session_state[comment_key] = None
            return {}

    @staticmethod
    def load_available_papers(source: Path) -> Dict[str, Any]:
        """加载可用试卷：优先通过后端 API 获取，如失败则回退到本地 JSON 模板。"""
        papers: Dict[str, Any] = {}

        # 1. 尝试 HTTP API（异步版）
        try:
            # ① 获取试卷 ID 列表
            exam_infos = api_client.list_exams()
            if exam_infos:
                # ② 获取每份试卷详情
                from schemas import ExamPaper
                for info in exam_infos:
                    try:
                        paper_json = api_client.get_exam_detail(info["exam_id"])
                        papers[paper_json["id"]] = ExamPaper(**paper_json)
                    except Exception as e:
                        logger.warning(f"获取试卷 {info['exam_id']} 详情失败: {e}")
                        continue
                if papers:
                    logger.info(f"从后端 API 加载了 {len(papers)} 套试卷模板")
                    return papers
        except Exception as e:
            logger.warning(f"通过 API 获取试卷列表失败: {e}")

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
        # 动态导入识别器类，支持无GPU环境
        recognizer_classes = {}
        
        try:
            from core.ocr.providers import CloudAPIRecognizer, FastAPIRemoteRecognizer
            recognizer_classes["api"] = CloudAPIRecognizer
            recognizer_classes["remote"] = FastAPIRemoteRecognizer
        except ImportError:
            pass
        
        # 检查是否启用本地GPU模式
        import os
        enable_local_gpu = os.getenv("ENABLE_LOCAL_GPU", "true").lower() == "true"
        
        if enable_local_gpu:
            try:
                from core.ocr.providers import LocalRecognizer
                recognizer_classes["local"] = LocalRecognizer
            except ImportError:
                pass
        
        if mode not in recognizer_classes:
            available_modes = list(recognizer_classes.keys())
            raise ValueError(f"未知的OCR识别器模式: '{mode}'. 可用模式: {available_modes}")
        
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
    def get_editable_ocr_text_key(student_id: int, question_id: int, key_prefix: str = "") -> str:
        """获取用于存储可编辑OCR文本的session_state键。"""
        base_key = f"ocr_text_{student_id}_{question_id}"
        return f"{key_prefix}_{base_key}" if key_prefix else base_key

    @staticmethod
    def get_score_key(student_id: int, question_id: int, key_prefix: str = "") -> str:
        """获取用于存储学生题目得分的session_state键。"""
        base_key = f"score_input_{student_id}_{question_id}"
        return f"{key_prefix}_{base_key}" if key_prefix else base_key

    @staticmethod
    def get_comment_key(student_id: int, question_id: int, key_prefix: str = "") -> str:
        """获取用于存储学生题目评分评论的session_state键。"""
        base_key = f"comment_input_{student_id}_{question_id}"
        return f"{key_prefix}_{base_key}" if key_prefix else base_key

    @staticmethod
    def get_manual_score_key(student_id: int, question_id: int, key_prefix: str = "") -> str:
        """获取用于存储学生题目人工分数的session_state键。"""
        base_key = f"manual_score_{student_id}_{question_id}"
        return f"{key_prefix}_{base_key}" if key_prefix else base_key

    @staticmethod
    def load_student_results_to_state(exam_id: str, student_id: int):
        """将指定学生的 OCR 及阅卷结果批量写入 st.session_state。

        数据来源改为后端 `/results/{exam_id}/{student_id}` API，避免直接访问数据库。
        """

        try:
            results = api_client.get_results_by_students(exam_id, student_id)
        except Exception as e:
            logger.error(f"获取学生 {student_id} 结果失败: {e}")
            return
        
        # 获取学生密号用于查询人工分数
        secret_code = SessionManager.get_student_code(student_id)
        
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
                
            # 人工分数
            manual_score_key = SessionManager.get_manual_score_key(student_id, qid)        
            # 加载人工分数
            if manual_score_key not in st.session_state:
                try:
                    manual_score = ResultService.get_student_manual_score(exam_id, secret_code, qid)
                    if manual_score is not None:
                        st.session_state[manual_score_key] = manual_score
                except Exception as e:
                    logger.error(f"获取学生 {student_id} 题目 {qid} 人工分数失败: {e}")
                    st.session_state[manual_score_key] = None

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
            f"manual_score_{student_id_to_clear}_",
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
    
    @staticmethod
    def get_current_student() -> Optional[dict]:
        """获取当前选中的学生对象。"""
        return st.session_state.get("selected_student")

    @staticmethod
    def set_current_student(student: dict):
        """设置当前选中的学生对象。"""
        st.session_state["selected_student"] = student

    @staticmethod
    def get_current_exam() -> Optional[str]:
        """获取当前选中的试卷ID。"""
        return st.session_state.get("selected_exam_id")

    @staticmethod
    def set_current_exam(exam_id: str):
        """设置当前选中的试卷ID。"""
        st.session_state["selected_exam_id"] = exam_id

    @staticmethod
    def get_score(student_id: int, question_id: int, key_prefix: str = "") -> Optional[float]:
        """获取指定学生某题的AI分数。"""
        return st.session_state.get(SessionManager.get_score_key(student_id, question_id, key_prefix))

    @staticmethod
    def set_score(student_id: int, question_id: int, score: float, key_prefix: str = ""):
        """设置指定学生某题的AI分数。"""
        st.session_state[SessionManager.get_score_key(student_id, question_id, key_prefix)] = score

    @staticmethod
    def get_manual_score(student_id: int, question_id: int, key_prefix: str = "") -> Optional[float]:
        """获取指定学生某题的人工分数。"""
        return st.session_state.get(SessionManager.get_manual_score_key(student_id, question_id, key_prefix))

    @staticmethod
    def set_manual_score(student_id: int, question_id: int, score: float, key_prefix: str = ""):
        """设置指定学生某题的人工分数。"""
        st.session_state[SessionManager.get_manual_score_key(student_id, question_id, key_prefix)] = score

    @staticmethod
    def get_ocr_text(student_id: int, question_id: int, key_prefix: str = "") -> Optional[str]:
        """获取指定学生某题的OCR文本。"""
        return st.session_state.get(SessionManager.get_editable_ocr_text_key(student_id, question_id, key_prefix))

    @staticmethod
    def set_ocr_text(student_id: int, question_id: int, text: str, key_prefix: str = ""):
        """设置指定学生某题的OCR文本。"""
        key = SessionManager.get_editable_ocr_text_key(student_id, question_id, key_prefix)
        st.session_state[key] = text
        # 同步更新 pristine 副本，确保后续对比不误判为用户更改
        st.session_state[f"pristine_{key}"] = text

    @staticmethod
    def set_comment(student_id: int, question_id: int, comment: str, key_prefix: str = ""):
        """设置指定学生某题的AI评语。"""
        st.session_state[SessionManager.get_comment_key(student_id, question_id, key_prefix)] = comment

    @staticmethod
    def get_current_exam_id() -> Optional[str]:
        """获取当前选中的试卷ID。"""
        return st.session_state.get("selected_exam_id")
    
    @staticmethod
    def get_ocr_text_for_student_question(student_id: int, question_id: int, key_prefix: str = "") -> Optional[str]:
        """获取指定学生某题的OCR文本。"""
        return st.session_state.get(SessionManager.get_editable_ocr_text_key(student_id, question_id, key_prefix))

    @staticmethod
    def clear_single_result_from_cache(student_id: int, question_id: int, key_prefix: str = ""):
        """从会话缓存中清除单条结果（文本、分数、评语），以便下次强制重新加载。"""
        text_key = SessionManager.get_editable_ocr_text_key(student_id, question_id, key_prefix)
        score_key = SessionManager.get_score_key(student_id, question_id, key_prefix)
        comment_key = SessionManager.get_comment_key(student_id, question_id, key_prefix)
        
        for key in [text_key, f"pristine_{text_key}", score_key, comment_key]:
            if key in st.session_state:
                del st.session_state[key]
        logger.info(f"已清除缓存: S={student_id}, Q={question_id}, Prefix={key_prefix}")

    @staticmethod
    def save_grading_progress(exam_id: str, question_id: int, page_num: int, answer_index: int, score_filter: Optional[float] = None, text_filter: Optional[str] = None):
        """
        保存阅卷进度到会话状态中，支持页面刷新后恢复
        
        Args:
            exam_id: 试卷ID
            question_id: 题目ID
            page_num: 当前页码
            answer_index: 当前答卷索引
            score_filter: 分数筛选条件
            text_filter: 文本筛选条件
        """
        import time
        
        if 'grading_progress_cache' not in st.session_state:
            st.session_state.grading_progress_cache = {}
        
        progress_key = f"{exam_id}_{question_id}_{score_filter if score_filter is not None else 'all'}_{text_filter if text_filter is not None else 'all'}"
        st.session_state.grading_progress_cache[progress_key] = {
            'exam_id': exam_id,
            'question_id': question_id,
            'page_num': page_num,
            'answer_index': answer_index,
            'score_filter': score_filter,
            'text_filter': text_filter,
            'timestamp': time.time()
        }
        
        logger.info(f"已保存阅卷进度: 试卷{exam_id}, 题目{question_id}, 页码{page_num}, 索引{answer_index}")

    @staticmethod
    def get_grading_progress(exam_id: str, question_id: int, score_filter: Optional[float] = None, text_filter: Optional[str] = None) -> Optional[Dict]:
        """
        获取指定试卷和题目的阅卷进度
        
        Args:
            exam_id: 试卷ID
            question_id: 题目ID
            score_filter: 分数筛选条件
            text_filter: 文本筛选条件           
        Returns:
            进度信息字典，如果没有缓存则返回None
        """
        if 'grading_progress_cache' not in st.session_state:
            return None
        
        progress_key = f"{exam_id}_{question_id}_{score_filter if score_filter is not None else 'all'}_{text_filter if text_filter is not None else 'all'}"
        return st.session_state.grading_progress_cache.get(progress_key)

    @staticmethod
    def clear_grading_progress(exam_id: str = None, question_id: int = None):
        """
        清除阅卷进度缓存
        
        Args:
            exam_id: 如果指定，只清除该试卷的进度
            question_id: 如果指定，只清除该题目的进度
        """
        if 'grading_progress_cache' not in st.session_state:
            return
        
        if exam_id is None and question_id is None:
            # 清除所有进度
            st.session_state.grading_progress_cache = {}
            logger.info("已清除所有阅卷进度缓存")
        else:
            # 清除指定条件的进度
            keys_to_remove = []
            for key, progress in st.session_state.grading_progress_cache.items():
                if (exam_id is None or progress['exam_id'] == exam_id) and \
                   (question_id is None or progress['question_id'] == question_id):
                    keys_to_remove.append(key)
            
            for key in keys_to_remove:
                del st.session_state.grading_progress_cache[key]
            
            logger.info(f"已清除匹配条件的阅卷进度缓存: 试卷{exam_id}, 题目{question_id}")

    @staticmethod
    def restore_grading_progress(exam_id: str, question_id: int, score_filter: Optional[float] = None, text_filter: Optional[str] = None) -> bool:
        """
        恢复阅卷进度到当前会话状态
        
        Args:
            exam_id: 试卷ID
            question_id: 题目ID
            score_filter: 分数筛选条件
            text_filter: 文本筛选条件           
        Returns:
            是否成功恢复进度
        """
        progress = SessionManager.get_grading_progress(exam_id, question_id, score_filter, text_filter)
        if not progress:
            return False
        
        mode_state = st.session_state.grading_by_question_mode
        
        # 恢复进度信息
        mode_state["current_page_num"] = progress['page_num']
        mode_state["current_answer_index"] = progress['answer_index']
        
        logger.info(f"已恢复阅卷进度: 试卷{exam_id}, 题目{question_id}, 页码{progress['page_num']}, 索引{progress['answer_index']}")
        return True
