"""
图片管理模块
负责从数据库获取图片信息以支持UI展示
"""

import logging
from pathlib import Path
from typing import List, Union, Optional, Dict, Tuple
from PIL import Image

# 使用后端客户端
from utils.backend_client import (
    get_exam_detail,
    list_students as api_list_students,
    list_images_by_student,
)

logger = logging.getLogger(__name__)

class ImageManager:
    """图片管理类 (数据库驱动)"""

    _exam_cache: Dict[str, Dict] = {}
    # (exam_id, student_id) -> List[Dict]
    _student_all_image_cache: Dict[Tuple[str, int], List[Dict]] = {}
    # (exam_id, student_id, question_id) -> List[Dict] 按题号拆分的二级缓存
    _student_question_cache: Dict[Tuple[str, int, int], List[Dict]] = {}

    @staticmethod
    def preprocess_image(image: Union[Image.Image, str, Path], max_size: int = 1024) -> Optional[Image.Image]:
        """
        预处理图片：调整尺寸以避免显存爆炸
        
        Args:
            image: PIL Image对象、图片路径字符串或Path对象
            max_size: 最大边长（像素）
        
        Returns:
            处理后的PIL Image对象，失败时返回None
        """
        try:
            # 如果传入的是路径，先打开图片
            if isinstance(image, (str, Path)):
                img = Image.open(image)
                logger.debug(f"正在预处理图片: {image}")
            else:
                img = image
            
            original_size = img.size
            
            # 计算缩放比例，保持宽高比
            if max(img.width, img.height) > max_size:
                ratio = max_size / max(img.width, img.height)
                new_width = int(img.width * ratio)
                new_height = int(img.height * ratio)
                img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
                logger.debug(f"图片已从 {original_size} 缩放至 {img.size}")
            else:
                logger.debug(f"图片尺寸 {original_size} 无需缩放")
            
            # 确保是RGB模式
            if img.mode != 'RGB':
                img = img.convert('RGB')
                logger.debug(f"图片已转换为RGB模式")
                
            return img
            
        except Exception as e:
            logger.error(f"图片预处理失败: {e}", exc_info=True)
            return None

    @staticmethod
    def get_display_student(exam_id: str) -> Optional[Dict]:
        """
        获取用于UI展示的第一个学生信息。
        "第一个"是按 'id' 排序的第一个学生，以确保每次展示一致。
        
        Args:
            exam_id: 考试ID。
            
        Returns:
            包含学生信息的字典 (e.g., {'id': 1, 'secret_code': '...'}), 或 None.
        """
        try:
            students = api_list_students(exam_id=exam_id)
            if not students:
                logger.warning(f"考试 '{exam_id}' 未找到任何学生记录。")
                return None
            
            # 仓库层返回的列表可能已排序，但为确保确定性再次排序
            students.sort(key=lambda s: s['id'])
            student = students[0]
            logger.info(f"为UI展示选择的学生 (考试 '{exam_id}'): "
                        f"ID={student['id']}, 密号={student['secret_code']}")
            return student
        except Exception as e:
            logger.error(f"获取用于展示的学生时出错 (考试 '{exam_id}'): {e}", exc_info=True)
            return None

    @staticmethod
    def assign_images_to_question(exam_id: str, question_id: int, student_id: int) -> List[Path]:
        """
        从数据库为特定学生和题目分配图片路径。
        
        Args:
            exam_id: 考试ID。
            question_id: 题目ID (必须与图片文件名中的题号匹配)。
            student_id: 学生ID。
            
        Returns:
            分配给该题目的图片文件绝对路径列表。
        """
        try:
            # --------------------------------------------------
            # 使用内存缓存减少远程 API 调用（按学生一次性拉取）
            # --------------------------------------------------
            cache_key = (exam_id, student_id)

            # 1. 缓存试卷信息（用于解析图片根目录）
            if exam_id not in ImageManager._exam_cache:
                exam_detail = get_exam_detail(exam_id=exam_id)
                if not exam_detail:
                    logger.error(f"获取试卷信息失败: exam_id='{exam_id}'")
                    return []
                ImageManager._exam_cache[exam_id] = exam_detail

            exam_detail = ImageManager._exam_cache[exam_id]
            from core.schemas import ExamPaper
            paper = ExamPaper(**exam_detail)

            if not paper.img_root_path:
                logger.error(f"试卷 '{exam_id}' 未配置图片根目录 (img_root_path)。")
                return []

            img_root = Path(paper.img_root_path).resolve()

            # 2. 若尚未缓存该学生所有图片，先拉取一次
            if cache_key not in ImageManager._student_all_image_cache:
                ImageManager._student_all_image_cache[cache_key] = list_images_by_student(
                    exam_id, student_id, question_id=None
                )

            # 3. 再按题号二级缓存，避免多次过滤
            q_cache_key = (*cache_key, question_id)
            if q_cache_key not in ImageManager._student_question_cache:
                all_records = ImageManager._student_all_image_cache[cache_key]
                ImageManager._student_question_cache[q_cache_key] = [
                    r for r in all_records if r.get("question_id") == question_id
                ]

            image_records = ImageManager._student_question_cache[q_cache_key]

            if not image_records:
                logger.debug(
                    f"缓存查询：未找到考试='{exam_id}', 学生ID='{student_id}', 题目ID='{question_id}' 对应的图片。"
                )
                return []

            image_paths = [img_root / img['img_path'] for img in image_records]
            existing_image_paths = []
            for p in image_paths:
                if p.is_file():
                    existing_image_paths.append(p)
                else:
                    logger.warning(f"图片文件在路径上不存在或不是文件，已跳过: {p}")
            
            existing_image_paths.sort()
            return existing_image_paths
            
        except Exception as e:
            logger.error(f"为题目分配图片时发生严重错误 (exam_id={exam_id}, q_id={question_id}): {e}", exc_info=True)
            return []