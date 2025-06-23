"""
通用工具函数模块
包含各种辅助功能
"""

import json
import logging
from typing import Dict, Any, Optional
from pathlib import Path

from core.schemas import ExamPaper


def load_exam_paper(paper_path: str) -> Optional[ExamPaper]:
    """
    从JSON文件加载试卷配置
    
    Args:
        paper_path: 试卷文件路径
        
    Returns:
        试卷对象，加载失败时返回None
    """
    try:
        with open(paper_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        exam_paper = ExamPaper(**data)
        logging.info(f"成功加载试卷: {exam_paper.name}")
        return exam_paper
        
    except Exception as e:
        logging.error(f"加载试卷失败: {e}")
        return None


def save_exam_paper(exam_paper: ExamPaper, paper_path: str) -> bool:
    """
    保存试卷配置到JSON文件
    
    Args:
        exam_paper: 试卷对象
        paper_path: 保存路径
        
    Returns:
        是否保存成功
    """
    try:
        # 确保目录存在
        Path(paper_path).parent.mkdir(parents=True, exist_ok=True)
        
        with open(paper_path, 'w', encoding='utf-8') as f:
            json.dump(exam_paper.model_dump(), f, ensure_ascii=False, indent=2)
        
        logging.info(f"试卷保存成功: {paper_path}")
        return True
        
    except Exception as e:
        logging.error(f"保存试卷失败: {e}")
        return False


def format_processing_time(seconds: float) -> str:
    """
    格式化处理时间
    
    Args:
        seconds: 秒数
        
    Returns:
        格式化的时间字符串
    """
    if seconds < 60:
        return f"{seconds:.1f}秒"
    elif seconds < 3600:
        minutes = seconds / 60
        return f"{minutes:.1f}分钟"
    else:
        hours = seconds / 3600
        return f"{hours:.1f}小时"


def calculate_accuracy_rate(total_questions: int, correct_questions: int) -> float:
    """
    计算准确率
    
    Args:
        total_questions: 总题目数
        correct_questions: 正确题目数
        
    Returns:
        准确率（0-1之间的小数）
    """
    if total_questions == 0:
        return 0.0
    return correct_questions / total_questions


__all__ = [
    "load_exam_paper",
    "save_exam_paper", 
    "format_processing_time",
    "calculate_accuracy_rate"
] 