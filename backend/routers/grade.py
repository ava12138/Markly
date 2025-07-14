from __future__ import annotations

from typing import List
from fastapi import APIRouter, HTTPException

from core.graders import perform_grade
from db import upsert_grade_result, get_exam_paper
from backend.schemas import GradeResponse, GradeItem, GradeRequest

router = APIRouter(
    prefix="/grade",
    tags=["智能评分"],
)


@router.post("/", response_model=GradeResponse, summary="批量阅卷")
async def grade_questions(req: GradeRequest):
    paper = get_exam_paper(req.exam_id)
    if not paper:
        raise HTTPException(status_code=404, detail=f"试卷 {req.exam_id} 不存在")

    qid_map = {q.id: q for q in paper.questions}
    questions, answers = [], []
    for item in req.answers:
        q = qid_map.get(item.question_id)
        if not q:
            raise HTTPException(status_code=400, detail=f"题目 {item.question_id} 不属于试卷 {req.exam_id}")
        questions.append(q)
        answers.append(item.answer_text)

    try:
        grade_results = perform_grade(questions, answers, req.mode, req.exam_id, req.student_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"评分失败: {exc}")

    resp_items: List[GradeItem] = []
    for gr in grade_results:
        try:
            # 🔧 CRITICAL: 根据skip_history参数决定是否记录历史
            user_id_for_history = None if req.skip_history else req.user_id
            upsert_grade_result(gr, user_id=user_id_for_history)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"写入阅卷结果失败: {exc}")
        resp_items.append(GradeItem(question_id=gr.question_id, score=gr.score, grader_comment=gr.grader_comment))

    return GradeResponse(results=resp_items) 