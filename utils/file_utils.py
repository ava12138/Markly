from __future__ import annotations
import json
from typing import Optional
import logging

from schemas import ExamPaper

logger = logging.getLogger(__name__)


def load_exam_paper(file_path: str) -> Optional[ExamPaper]:
    """从JSON文件加载试卷模板"""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return ExamPaper(**data)
    except FileNotFoundError:
        logger.error(f"试卷文件未找到: {file_path}")
        return None
    except json.JSONDecodeError:
        logger.error(f"试卷文件JSON格式错误: {file_path}")
        return None
    except Exception as e:
        logger.error(f"加载试卷文件时发生未知错误: {e}", exc_info=True)
        return None


def save_exam_paper(exam_paper: ExamPaper, file_path: str) -> bool:
    """将试卷模板保存为JSON文件"""
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(exam_paper.model_dump(), f, ensure_ascii=False, indent=4)
        return True
    except Exception as e:
        logger.error(f"保存试卷文件时发生错误: {e}", exc_info=True)
        return False 