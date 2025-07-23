from __future__ import annotations

"""backend.schemas
后端 FastAPI 层专用的请求 / 响应 Pydantic 模型，与 core.schemas 解耦。
"""

from typing import List, Optional
from pydantic import BaseModel, Field

from schemas import ExamPaper


class OCRRequest(BaseModel):
    """OCR 请求的完整数据模型"""
    image_b64: str = Field(..., description="图片 Base64 字符串，不含 data 前缀")
    mode: str = Field("local", description="OCR 识别模式，默认 local")
    question_type: Optional[str] = Field(None, description="题目类型，可影响 prompt")


class OCRResponse(BaseModel):
    text: str = Field(..., description="识别返回的文本内容")


class AnswerItem(BaseModel):
    """单个题目的学生答案信息。"""
    question_id: int
    answer_text: str


class GradeRequest(BaseModel):
    exam_id: Optional[str] = None
    answers: List[AnswerItem]
    mode: str = "local"

class GradeItem(BaseModel):
    question_id: int
    score: float
    grader_comment: str

class GradeResponse(BaseModel):
    """评分结果响应"""
    results: List[GradeItem]

class BatchGradeUngradedRequest(BaseModel):
    """批量处理未评分数据的请求模型"""
    exam_id: str
    mode: str = "api"
    user_id: Optional[int] = None  # 操作用户ID，用于记录历史


class BatchGradeUngradedResponse(BaseModel):
    """批量处理未评分数据的响应模型"""
    total_processed: int = Field(..., description="总处理数量")
    success_count: int = Field(..., description="成功处理数量")
    failed_count: int = Field(..., description="失败处理数量")
    results: List[GradeItem] = Field(..., description="评分结果列表")
    errors: List[str] = Field(default=[], description="错误信息列表")


class UpsertOcrRequest(BaseModel):
    """用于保存OCR结果的请求体"""
    exam_id: str
    student_id: int
    question_id: int
    text: str
    user_id: Optional[int] = None


class UpsertGradeRequest(BaseModel):
    """用于保存评分结果的请求体"""
    exam_id: str
    student_id: int
    answers: List[GradeItem]
    user_id: Optional[int] = None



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


class ExamCreationRequest(BaseModel):
    """创建或更新试卷的请求体。"""
    exam_paper: ExamPaper
    img_root_path: Optional[str] = Field(None, description="图片根目录的绝对路径")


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
    question_id: Optional[int] = Field(None, description="题号（若适用）")
    question_type: Optional[str] = Field(None, description="题目类型")
    full_path: str = Field(..., description="图片完整路径")


class ImagesResponse(BaseModel):
    """/images/{exam_id} 端点的返回结构。"""

    exam_id: str = Field(..., description="考试 ID")
    images: List[ImageInfo]


# ===== 认证相关 API 模型 =====

class LoginRequest(BaseModel):
    """用户登录请求"""
    username: str = Field(..., description="用户名")
    password: str = Field(..., description="密码")


class LoginResponse(BaseModel):
    """用户登录响应"""
    access_token: str = Field(..., description="访问令牌")
    token_type: str = Field(default="bearer", description="令牌类型")
    user: "UserInfo" = Field(..., description="用户信息")


class RegisterRequest(BaseModel):
    """用户注册请求"""
    username: str = Field(..., description="用户名", min_length=3, max_length=50)
    password: str = Field(..., description="密码", min_length=4)
    full_name: Optional[str] = Field(default=None, description="真实姓名")


class UserInfo(BaseModel):
    """用户信息（不包含敏感信息）"""
    id: int = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    full_name: Optional[str] = Field(default=None, description="真实姓名")
    role: str = Field(..., description="用户角色")
    is_active: bool = Field(..., description="是否激活")
    created_at: Optional[str] = Field(default=None, description="创建时间")


class UsersResponse(BaseModel):
    """用户列表响应"""
    users: List[UserInfo]


class MessageResponse(BaseModel):
    """通用消息响应"""
    message: str = Field(..., description="响应消息")


class GradingHistoryInfo(BaseModel):
    """阅卷历史信息"""
    id: int = Field(..., description="历史记录ID")
    exam_id: str = Field(..., description="考试ID")
    student_id: int = Field(..., description="学生ID")
    question_id: int = Field(..., description="题目ID")
    user_id: int = Field(..., description="操作用户ID")
    operation_type: str = Field(..., description="操作类型")
    old_value: Optional[str] = Field(default=None, description="旧值")
    new_value: Optional[str] = Field(default=None, description="新值")
    old_score: Optional[float] = Field(default=None, description="旧分数")
    new_score: Optional[float] = Field(default=None, description="新分数")
    operation_timestamp: str = Field(..., description="操作时间")


class GradingHistoryResponse(BaseModel):
    """阅卷历史响应"""
    exam_id: str = Field(..., description="考试ID")
    history: List[GradingHistoryInfo]


# ===== 统计信息相关 API 模型 =====

class ExamStatsInfo(BaseModel):
    """单个试卷的统计信息"""
    exam_id: str = Field(..., description="试卷ID")
    exam_name: str = Field(..., description="试卷名称")
    total_students: int = Field(..., description="学生总数")
    total_questions: int = Field(..., description="题目总数")
    ocr_progress: float = Field(..., description="OCR识别进度 (0.0-1.0)")
    grading_progress: float = Field(..., description="评分进度 (0.0-1.0)")
    avg_score: Optional[float] = Field(None, description="平均分")
    max_score: Optional[float] = Field(None, description="最高分")
    min_score: Optional[float] = Field(None, description="最低分")


class SystemOverviewResponse(BaseModel):
    """系统概览统计响应"""
    total_exams: int = Field(..., description="试卷总数")
    total_students: int = Field(..., description="学生总数")
    total_questions: int = Field(..., description="题目总数")
    total_ocr_tasks: int = Field(..., description="OCR任务总数")
    completed_ocr_tasks: int = Field(..., description="已完成OCR任务数")
    total_grading_tasks: int = Field(..., description="评分任务总数")
    completed_grading_tasks: int = Field(..., description="已完成评分任务数")
    overall_ocr_progress: float = Field(..., description="全局OCR进度 (0.0-1.0)")
    overall_grading_progress: float = Field(..., description="全局评分进度 (0.0-1.0)")
    recent_activity_count: int = Field(..., description="最近活动数量")
    exams: List[ExamStatsInfo] = Field(..., description="各试卷详细统计")


