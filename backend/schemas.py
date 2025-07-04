from __future__ import annotations

"""backend.schemas
后端 FastAPI 层专用的请求 / 响应 Pydantic 模型，与 core.schemas 解耦。
"""

from typing import List, Optional
from pydantic import BaseModel, Field


class OCRRequest(BaseModel):
    """OCR 请求的查询参数部分（除文件外）。"""

    exam_id: str = Field(..., description="考试 ID")
    student_id: int = Field(..., description="学生 ID")
    question_id: int = Field(..., description="题目 ID")
    mode: str = Field("local", description="OCR 识别模式，默认 local")
    question_type: Optional[str] = Field(None, description="题目类型，可影响 prompt")


class OCRResponse(BaseModel):
    text: str = Field(..., description="识别返回的文本内容")


class AnswerItem(BaseModel):
    """单个题目的学生答案信息。"""

    question_id: int
    answer_text: str


class GradeRequest(BaseModel):
    exam_id: str
    student_id: int
    answers: List[AnswerItem]
    mode: str = "local"


class GradeItem(BaseModel):
    question_id: int
    score: float
    grader_comment: str


class GradeResponse(BaseModel):
    results: List[GradeItem]


class QuestionResult(BaseModel):
    question_id: int
    recognized_text: Optional[str] = None
    score: Optional[float] = None
    grader_comment: Optional[str] = None


class StudentResultsResponse(BaseModel):
    exam_id: str
    student_id: int
    results: List[QuestionResult]


class ExamInfo(BaseModel):
    """单份试卷的概要信息。"""

    exam_id: str = Field(..., description="试卷/考试 ID")
    name: str = Field(..., description="试卷名称")
    description: Optional[str] = Field(None, description="试卷描述")
    total_score: float = Field(..., description="试卷总分")


class ExamsResponse(BaseModel):
    """/exams 端点的返回结构。"""

    exams: List[ExamInfo]


class StudentInfo(BaseModel):
    """学生信息摘要。"""

    id: int = Field(..., description="学生数据库 ID")
    secret_code: str = Field(..., description="学生密号/准考证号")
    total_score: Optional[float] = Field(None, description="学生当前总分")


class StudentsResponse(BaseModel):
    """/students/{exam_id} 端点的返回结构。"""

    exam_id: str = Field(..., description="考试 ID")
    students: List[StudentInfo]


class ImageInfo(BaseModel):
    """图片记录信息。"""

    id: int = Field(..., description="图片记录主键 ID")
    exam_id: str = Field(..., description="考试 ID")
    student_id: int = Field(..., description="学生 ID")
    img_type: str = Field(..., description="图片类型，例如 answer/info/card_a")
    level1_dir: str = Field(..., description="图片所在一级目录名称")
    level2_dir: str = Field(..., description="图片所在二级目录名称")
    question_id: Optional[int] = Field(None, description="题号（若适用）")
    img_path: str = Field(..., description="相对于 img_root_path 的图片路径")
    secret_code: str = Field(..., description="学生密号")


class ImagesResponse(BaseModel):
    """/images/{exam_id} 端点的返回结构。"""

    exam_id: str = Field(..., description="考试 ID")
    images: List[ImageInfo] 