from __future__ import annotations

"""backend.routers.exams
提供与试卷模板相关的读取接口。
"""

from typing import List

from fastapi import APIRouter, HTTPException

from db import list_exam_papers, get_exam_paper, save_exam_paper
from schemas import ExamPaper
from backend.schemas import (
    ExamInfo, ExamsResponse, ExamCreationRequest, MessageResponse, 
    BaseResponse, create_data_response, create_error_response_pydantic
)
from backend.error_codes import ErrorCodes
import logging

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/exams",
    tags=["试卷与考试"],
)


@router.post("/", response_model=BaseResponse, summary="创建或更新一份试卷")
async def create_or_update_exam(request: ExamCreationRequest) -> MessageResponse:
    """接收试卷数据并保存到数据库。"""
    try:
        save_exam_paper(
            exam_paper=request.exam_paper, 
            img_root_path=request.img_root_path
        )
        return create_data_response({"message": f"试卷 '{request.exam_paper.id}' 已成功保存。"})
    except Exception as e:
        logger.error(f"保存试卷失败: {e}", exc_info=True)
        return create_error_response_pydantic(
            ErrorCodes.EXAM_SAVE_FAILED,
            f"保存试卷失败: {str(e)}"
        )


@router.get("/", response_model=BaseResponse, summary="列出所有试卷模板")
async def list_exams() -> ExamsResponse:
    """列出系统中已注册的所有试卷模板。

    Returns:
        ExamsResponse: 包含试卷概要信息的列表。
    """
    try:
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
        return create_data_response({
            "exams": [exam.model_dump() for exam in exams]
        })
    except Exception as e:
        logger.error(f"获取试卷列表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取试卷列表失败: {str(e)}")

# ---------------------------------------------------------------------
# 试卷详情端点
# ---------------------------------------------------------------------

@router.get("/{exam_id}", response_model=BaseResponse, summary="获取试卷详情")
async def get_exam_detail(exam_id: str) -> ExamPaper:
    """根据考试 ID 返回完整的试卷模板（含题目列表）。"""
    paper = get_exam_paper(exam_id)
    if not paper:
        logger.error(f"试卷 {exam_id} 不存在")
        return create_error_response_pydantic(ErrorCodes.EXAM_NOT_FOUND)
    return create_data_response(paper.model_dump()) 

@router.get("/info/{exam_id}", response_model=BaseResponse, summary="获取试卷信息")
async def get_exam_info(exam_id: str) -> ExamInfo:
    """根据考试 ID 返回试卷信息。"""
    paper = get_exam_paper(exam_id)
    if not paper:
        logger.error(f"试卷 {exam_id} 不存在")
        return create_error_response_pydantic(ErrorCodes.EXAM_NOT_FOUND)
    exam_info = ExamInfo(
        exam_id=paper.id,
        name=paper.name,
        description=getattr(paper, "description", None),
        total_score=paper.total_score,
    )
    return create_data_response(exam_info.model_dump())