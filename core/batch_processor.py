"""
批量处理模块
负责批量OCR识别和批量阅卷的核心逻辑
"""

import streamlit as st
import logging
import time
import json
from pathlib import Path
from PIL import Image
from typing import List, Callable, Optional

from core.schemas import ExamPaper, GradingResult
from core.ocr import get_recognizer
from core.graders import get_grader
from core.prompts import OcrPrompts

from utils.text_processing import smart_latex_formatter
from utils.session_manager import SessionManager
from utils.image_manager import ImageManager

logger = logging.getLogger(__name__)

class BatchProcessor:
    """批量处理器类"""
    
    def __init__(self, project_root: Path):
        """
        初始化批量处理器
        
        Args:
            project_root: 项目根目录路径
        """
        self.project_root = project_root
        self.results_dir = project_root / "results"
        self.results_dir.mkdir(exist_ok=True)
    
    def run_batch_grading(self, exam_paper: ExamPaper, grader_mode: str, 
                         on_progress: Optional[Callable] = None):
        """
        批量阅卷函数 - 只更新批阅结果，不影响识别结果和内容预览
        
        Args:
            exam_paper: 试卷对象
            grader_mode: 阅卷模式
            on_progress: 进度回调函数
        """
        # 获取当前使用的OCR模式（用于文件名）
        ocr_mode = st.session_state.get('current_ocr_mode', 'unknown')
        
        grader = get_grader(mode=grader_mode)
        questions_to_grade = []
        student_answers = []

        # 读取已有的识别结果进行阅卷，不修改识别结果本身
        for q in exam_paper.questions:
            final_text = st.session_state.get(f"edited_text_{q.id}")
            if final_text is not None:
                questions_to_grade.append(q)
                student_answers.append(final_text)
                logger.debug(f"准备阅卷题目 {q.id}，使用识别结果: {final_text[:50]}...")

        if not questions_to_grade:
            raise ValueError("没有可供阅卷的题目（请确保已完成识别）")

        def progress_callback(percentage, text):
            if on_progress:
                on_progress(percentage, text)

        grading_results = grader.grade_batch(
            questions_to_grade, 
            student_answers,
            on_progress=progress_callback
        )
        
        # 保存结果到session state
        self._save_grading_results_to_state(grading_results)
        
        # 保存结果到文件
        self._save_grading_results_to_file(exam_paper, grading_results, ocr_mode, grader_mode)
        
        logger.info(f"批量阅卷完成，共处理 {len(grading_results)} 道题目")
        return grading_results
    
    def run_auto_recognition(self, exam_paper: ExamPaper, ocr_mode: str,
                            on_progress: Optional[Callable] = None):
        """
        自动OCR识别函数 - 更新识别结果和内容预览，清空之前的批阅结果
        
        Args:
            exam_paper: 试卷对象
            ocr_mode: OCR模式
            on_progress: 进度回调函数
        """
        answer_dir = self.project_root / "input_images" / "answer"
        
        # 检查答案目录
        if not ImageManager.check_answer_directory(answer_dir):
            raise ValueError(f"答案目录 `{answer_dir}` 为空或不存在")

        # 获取图片文件
        image_files = ImageManager.get_image_files(answer_dir)
        if not image_files:
            raise ValueError(f"在 `{answer_dir}` 中未找到图片文件")

        # 验证图片数量
        if not ImageManager.validate_image_count(exam_paper, image_files):
            sorted_questions = sorted(exam_paper.questions, key=lambda q: q.id)
            total_blanks = sum(q.num_blanks for q in sorted_questions)
            raise ValueError(f"图片数量不足。试卷需要 {total_blanks} 张图片，但只找到了 {len(image_files)} 张")

        # 清空OCR相关状态和批阅结果，开始新的识别流程
        sorted_questions = sorted(exam_paper.questions, key=lambda q: q.id)
        self._clear_question_states(sorted_questions)
        
        # 执行OCR识别
        self._perform_ocr_recognition(sorted_questions, image_files, ocr_mode, on_progress)
        
        logger.info("OCR识别完成，识别结果已更新，之前的批阅结果已清空")
    
    def _clear_question_states(self, sorted_questions: List):
        """清空题目状态"""
        for q in sorted_questions:
            state = SessionManager.get_question_state(q.id)
            logger.debug(f"开始识别前清空题目 {q.id} 的所有状态（包括批阅结果）")
            # 重新开始识别时，清空所有状态包括批阅结果
            state.clear()
            state["assigned_images"] = []
            state["grade_info"] = None  # 清空批阅结果
            state["error"] = None
            logger.debug(f"题目 {q.id} 状态已重置，准备开始新的识别")
    
    def _perform_ocr_recognition(self, sorted_questions: List, image_files: List[Path], 
                                ocr_mode: str, on_progress: Optional[Callable] = None):
        """执行OCR识别"""
        image_iterator = iter(image_files)
        recognizer = get_recognizer(ocr_mode)
        
        for i, q in enumerate(sorted_questions):
            if on_progress:
                progress_percentage = (i + 1) / len(sorted_questions)
                on_progress(progress_percentage, f"正在处理题目 {q.id} (需要 {q.num_blanks} 张图片)...")
            
            logger.info(f"Processing question {q.id}, requires {q.num_blanks} blanks.")

            state = SessionManager.get_question_state(q.id)
            images_for_question = []
            
            if q.num_blanks > 0:
                try:
                    for _ in range(q.num_blanks):
                        images_for_question.append(next(image_iterator))
                except StopIteration:
                    logger.error(f"Logic error: Ran out of images unexpectedly for question {q.id}")
                    break
            
            state["assigned_images"] = images_for_question
            logger.info(f"Assigned {len(images_for_question)} images to question {q.id}.")

            if not images_for_question:
                # Initialize text as empty if no images are assigned (e.g., num_blanks is 0)
                st.session_state[f"edited_text_{q.id}"] = ""
                continue

            # 处理单个题目的OCR识别
            self._process_question_ocr(q, images_for_question, recognizer, ocr_mode)
    
    def _process_question_ocr(self, question, images_for_question: List[Path], 
                             recognizer, ocr_mode: str):
        """处理单个题目的OCR识别"""
        ocr_texts_for_question = []
        
        for img_path in images_for_question:
            try:
                image = Image.open(img_path)
                
                # 根据 ocr_mode 决定识别器类型
                prompt = OcrPrompts.get_prompt(ocr_mode, question.question_type)

                logger.info(f"Recognizing image {img_path.name} for question {question.id} with prompt: {prompt}")
                ocr_text = recognizer.recognize(image, prompt)
                
                # 根据题型智能处理LaTeX格式
                processed_text = smart_latex_formatter(ocr_text or "", question.question_type)
                ocr_texts_for_question.append(processed_text)
                
            except Exception as e:
                error_msg = f"[{img_path.name} 识别失败: {e}]"
                logger.error(error_msg)
                ocr_texts_for_question.append(error_msg)
        
        final_text = "; ".join(filter(None, ocr_texts_for_question))
        st.session_state[f"edited_text_{question.id}"] = final_text
    
    def _save_grading_results_to_state(self, grading_results: List[GradingResult]):
        """将阅卷结果保存到session state"""
        for result in grading_results:
            state = SessionManager.get_question_state(result.question_id)
            grade_data = result.model_dump()
            state['grade_info'] = grade_data
            logger.info(f"题目 {result.question_id} 批阅结果已保存到 session state: {grade_data}")
            logger.debug(f"题目 {result.question_id} 保存后的完整 state: {state}")
    
    def _save_grading_results_to_file(self, exam_paper: ExamPaper, grading_results: List[GradingResult],
                                     ocr_mode: str, grader_mode: str):
        """将阅卷结果保存到文件"""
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

        timestamp = time.strftime("%Y%m%d-%H%M%S")
        # 在文件名中包含OCR模式和阅卷模式
        file_path = self.results_dir / f"{exam_paper.id}_grading_{timestamp}_{ocr_mode}_{grader_mode}.json"
        
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(results_to_save, f, ensure_ascii=False, indent=4)
        
        logger.info(f"阅卷结果已保存至: {file_path}")
        return file_path 