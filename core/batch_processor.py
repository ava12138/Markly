"""
批量处理模块
负责批量OCR识别和批量阅卷的核心逻辑
"""
import logging
from typing import Callable, List, Optional, Dict, Any, Tuple

from PIL import Image
from concurrent.futures import ThreadPoolExecutor, as_completed

from core.ocr import perform_ocr
from core.graders import perform_grade
from core.schemas import ExamPaper, OcrResult, Question, GradeResult
from core.db import (
    get_exam_paper,
    upsert_ocr_result,
    upsert_grade_result,
    list_students,
    get_ocr_results_for_student,
)
from utils.image_manager import ImageManager

logger = logging.getLogger(__name__)


class BatchProcessor:
    """
    负责执行批量处理任务，如自动识别和自动阅卷。
    完全无状态，不依赖 Streamlit Session State。
    """

    def __init__(self, max_workers: int = 4):
        """初始化批量处理器"""
        self.max_workers = max_workers
        logger.info(f"BatchProcessor initialized with max_workers={self.max_workers}.")

    def run_auto_recognition(self, exam_id: str, ocr_mode: str, on_progress: Optional[Callable] = None):
        """对指定试卷的所有学生的所有题目进行批量OCR识别。"""
        students = list_students(exam_id)
        exam_paper = get_exam_paper(exam_id)
        if not exam_paper or not students:
            logger.warning(f"无法为考试 {exam_id} 执行批量识别：未找到试卷或学生。")
            return

        tasks: List[Tuple[OcrResult, str, str]] = []
        for student in students:
            for question in exam_paper.questions:
                ocr_task = OcrResult(exam_id=exam_id, student_id=student['id'], question_id=question.id)
                tasks.append((ocr_task, question.question_type, ocr_mode))

        total_tasks = len(tasks)
        if on_progress:
            on_progress(0, f"准备处理 {total_tasks} 项识别任务...")

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {executor.submit(self._perform_single_ocr, *task): task for task in tasks}
            for i, future in enumerate(as_completed(futures)):
                try:
                    future.result()
                except Exception:
                    # Logging is handled inside the worker
                    pass
                if on_progress:
                    on_progress((i + 1) / total_tasks, f"已处理 {i+1}/{total_tasks} 项任务...")
        logger.info(f"考试 '{exam_id}' 的批量识别全部完成。")

    def _perform_single_ocr(self, ocr_task: OcrResult, question_type: str, ocr_mode: str):
        """处理单个识别任务：获取图片、执行OCR、保存结果。"""
        try:
            # 获取题目信息以获取裁切坐标
            exam_paper = get_exam_paper(ocr_task.exam_id)
            question = None
            if exam_paper:
                question = exam_paper.get_question(ocr_task.question_id)
            
            image_paths = ImageManager.assign_images_to_question(
                ocr_task.exam_id, ocr_task.question_id, ocr_task.student_id
            )
            if not image_paths:
                return

            ocr_texts = []
            for img_path in image_paths:
                if not img_path.exists():
                    logger.warning(f"图片不存在，跳过: {img_path}")
                    continue
                
                # 读取图片并处理
                image = Image.open(img_path)
                processed_image = image
                
                # 只对填空题进行裁切
                if question and question.question_type == "fill_blank" and question.crop_coordinates:
                    logger.info(f"批处理 - 填空题{question.id}进行裁切: {question.crop_coordinates}")
                    cropped_image = ImageManager.crop_image(image, question.crop_coordinates)
                    if cropped_image:
                        processed_image = cropped_image
                        logger.debug(f"批处理 - 图片已裁切，原尺寸: {image.size}, 裁切后: {processed_image.size}")
                    else:
                        logger.warning(f"批处理 - 图片裁切失败，使用原图")
                
                # 使用高层接口，保持与UI层一致的逻辑
                text = perform_ocr(processed_image, ocr_mode, question_type=question_type)
                ocr_texts.append(text)
                
                # 关闭图片资源
                if processed_image != image:
                    processed_image.close()
                image.close()
            
            ocr_task.recognized_text = "; ".join(filter(None, ocr_texts))
            upsert_ocr_result(ocr_task)
        except Exception as e:
            logger.error(f"OCR 任务失败: 学生 {ocr_task.student_id}, 题目 {ocr_task.question_id}. 错误: {e}", exc_info=True)
            raise

    def run_batch_grading(self, exam_id: str, grader_mode: str, on_progress: Optional[Callable] = None) -> List[GradeResult]:
        """批量阅卷函数。从数据库读取OCR结果，批量评分后将结果写回数据库。"""
        exam_paper = get_exam_paper(exam_id)
        students = list_students(exam_id)
        if not exam_paper or not students:
            logger.warning(f"无法为考试 {exam_id} 执行批量评分：未找到试卷或学生。")
            return []

        logger.info(f"Starting batch grading for exam '{exam_id}' using '{grader_mode}' grader.")
        all_grade_results: List[GradeResult] = []
        total_students = len(students)

        for i, student in enumerate(students):
            student_id = student['id']
            if on_progress:
                on_progress((i + 1) / total_students, f"正在处理学生 {student_id} 的试卷...")

            ocr_results_list: List[OcrResult] = get_ocr_results_for_student(exam_id, student_id)
            if not ocr_results_list:
                logger.warning(f"未找到学生 {student_id} 的 OCR 结果，跳过评分。")
                continue
            
            ocr_results_map: Dict[int, str] = {res.question_id: res.recognized_text for res in ocr_results_list if res.recognized_text}

            questions_to_grade: List[Question] = [q for q in exam_paper.questions if q.id in ocr_results_map]
            student_answers: List[str] = [ocr_results_map[q.id] for q in questions_to_grade]

            if not questions_to_grade:
                continue

            grade_results: List[GradeResult] = perform_grade(questions_to_grade, student_answers, grader_mode, exam_id, student_id)

            for grade_result in grade_results:
                upsert_grade_result(grade_result)
            
            all_grade_results.extend(grade_results)
            logger.info(f"学生 {student_id} 的试卷评分完成。")
        
        logger.info(f"考试 '{exam_id}' 的批量评分全部完成。")
        return all_grade_results

    def _save_grading_results_to_state(self, grading_results: List[GradeResult]):
        # Implementation of _save_grading_results_to_state method
        pass

    def _save_grading_results_to_file(self, exam_paper: ExamPaper, grading_results: List[GradeResult],
                                     ocr_mode: str, grader_mode: str):
        # Implementation of _save_grading_results_to_file method
        pass 