from __future__ import annotations

"""backend.routers.exams
提供与试卷模板相关的读取接口。
"""

from typing import List

from fastapi import APIRouter, HTTPException

from core.db.exam_repo import list_exam_papers, get_exam_paper
from ..schemas import ExamInfo, ExamsResponse
from core.schemas import ExamPaper

router = APIRouter()


@router.get("/", response_model=ExamsResponse, summary="列出所有试卷模板")
async def list_exams() -> ExamsResponse:
    """列出系统中已注册的所有试卷模板。

    Returns:
        ExamsResponse: 包含试卷概要信息的列表。
    """
    papers = list_exam_papers()
    exams: List[ExamInfo] = []
    for paper in papers.values():
        exams.append(
            ExamInfo(
                exam_id=paper.id,
                name=paper.name,
                description=getattr(paper, "description", None),
                total_score=paper.total_score,
            )
        )
    return ExamsResponse(exams=exams)


# ---------------------------------------------------------------------
# 试卷详情端点
# ---------------------------------------------------------------------

@router.get("/{exam_id}", response_model=ExamPaper, summary="获取试卷详情")
async def get_exam_detail(exam_id: str) -> ExamPaper:
    """根据考试 ID 返回完整的试卷模板（含题目列表）。"""
    paper = get_exam_paper(exam_id)
    if not paper:
        raise HTTPException(status_code=404, detail=f"试卷 {exam_id} 不存在")
    return paper 