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
    从JSON文件加载试卷配置。
    
    @deprecated: 此函数用于从旧的JSON文件格式加载。新代码应优先使用 `core.db.get_exam_paper` 从数据库加载。
    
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
    保存试卷配置到JSON文件。

    @deprecated: 此函数用于将试卷备份为JSON。新代码应优先使用 `core.db.save_exam_paper` 保存到数据库。
    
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


__all__ = [
    "load_exam_paper",
    "save_exam_paper",
] 