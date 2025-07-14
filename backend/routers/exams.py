from __future__ import annotations

"""backend.routers.exams
提供与试卷模板相关的读取接口。
"""

from typing import List

from fastapi import APIRouter, HTTPException

from db import list_exam_papers, get_exam_paper, save_exam_paper
from schemas import ExamPaper
from backend.schemas import ExamInfo, ExamsResponse, ExamCreationRequest, MessageResponse

router = APIRouter(
    prefix="/exams",
    tags=["试卷与考试"],
)


@router.post("/", response_model=MessageResponse, summary="创建或更新一份试卷")
async def create_or_update_exam(request: ExamCreationRequest) -> MessageResponse:
    """接收试卷数据并保存到数据库。"""
    try:
        save_exam_paper(
            exam_paper=request.exam_paper, 
            img_root_path=request.img_root_path
        )
        return MessageResponse(message=f"试卷 '{request.exam_paper.id}' 已成功保存。")
    except Exception as e:
        # 在真实应用中，这里应该有更详细的日志记录
        raise HTTPException(status_code=500, detail=f"保存试卷失败: {str(e)}")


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

@router.get("/info/{exam_id}", response_model=ExamInfo, summary="获取试卷信息")
async def get_exam_info(exam_id: str) -> ExamInfo:
    """根据考试 ID 返回试卷信息。"""
    paper = get_exam_paper(exam_id)
    if not paper:
        raise HTTPException(status_code=404, detail=f"试卷 {exam_id} 不存在")
    return ExamInfo(
        exam_id=paper.id,
        name=paper.name,
        description=getattr(paper, "description", None),
        total_score=paper.total_score,
    )