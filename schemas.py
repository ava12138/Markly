"""
数据模型定义
定义系统中使用的所有数据结构
"""
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime
from dataclasses import dataclass
import os


class Question(BaseModel):
    """题目数据模型"""
    id: int = Field(..., description="题目ID")
    content: str = Field(..., description="题目内容")
    standard_answer: str = Field(..., description="标准答案")
    score: float = Field(..., description="题目分值")
    explanation: Optional[str] = Field(default=None, description="主观题的评分标准或解析")
    crop_coordinates: Dict[str, Any] = Field(..., description="裁剪坐标，支持多层嵌套")
    question_type: str = Field(default="fill_blank", description="题目类型：fill_blank (填空题), subjective (主观题)")
    num_blanks: int = Field(default=1, description="题目所需答案图片的数量（例如填空题的空数）")


class ExamPaper(BaseModel):
    """试卷数据模型"""
    id: str = Field(..., description="试卷ID")
    name: str = Field(..., description="试卷名称")
    description: str = Field(default="", description="试卷描述")
    total_score: float = Field(..., description="试卷总分")
    questions: List[Question] = Field(..., description="题目列表")
    img_root_path: Optional[str] = Field(default=None, description="图片根目录")

    def get_question(self, question_id: int) -> Optional[Question]:
        """根据题目ID获取题目对象"""
        for q in self.questions:
            if q.id == question_id:
                return q
        return None


class OcrResult(BaseModel):
    """
    OCR识别结果的数据模型，对应 'results' 表中的识别相关字段。
    这是识别流程的直接产出。
    """
    exam_id: str
    student_id: int
    question_id: int
    recognized_text: Optional[str] = Field(default=None, description="OCR识别出的原始或后处理文本")


class GradeResult(BaseModel):
    """
    阅卷结果的数据模型，对应 'results' 表中的阅卷相关字段。
    这是阅卷流程的直接产出。
    """
    exam_id: str
    student_id: int
    question_id: int
    score: float = Field(..., description="单题得分")
    grader_comment: Optional[str] = Field(default=None, description="阅卷员或大模型的评语/给分理由")
    created_by: Optional[int] = Field(default=None, description="创建用户ID")
    updated_by: Optional[int] = Field(default=None, description="更新用户ID")


class User(BaseModel):
    """用户数据模型"""
    id: Optional[int] = Field(default=None, description="用户ID")
    username: str = Field(..., description="用户名")
    full_name: Optional[str] = Field(default=None, description="真实姓名")
    role: str = Field(default="teacher", description="用户角色：admin, teacher, reviewer")
    is_active: bool = Field(default=True, description="是否激活")
    created_at: Optional[datetime] = Field(default=None, description="创建时间")
    updated_at: Optional[datetime] = Field(default=None, description="更新时间")


class UserCreate(BaseModel):
    """用户创建模型"""
    username: str = Field(..., description="用户名", min_length=3, max_length=50)
    password: str = Field(..., description="密码", min_length=4)
    full_name: Optional[str] = Field(default=None, description="真实姓名")
    role: str = Field(default="teacher", description="用户角色")


class UserLogin(BaseModel):
    """用户登录模型"""
    username: str = Field(..., description="用户名")
    password: str = Field(..., description="密码")


class UserSession(BaseModel):
    """用户会话模型"""
    id: Optional[int] = Field(default=None, description="会话ID")
    user_id: int = Field(..., description="用户ID")
    session_token: str = Field(..., description="会话令牌")
    expires_at: datetime = Field(..., description="过期时间")
    created_at: Optional[datetime] = Field(default=None, description="创建时间")


class GradingHistory(BaseModel):
    """阅卷历史记录模型"""
    id: Optional[int] = Field(default=None, description="历史记录ID")
    exam_id: str = Field(..., description="考试ID")
    student_id: int = Field(..., description="学生ID")
    question_id: int = Field(..., description="题目ID")
    user_id: int = Field(..., description="操作用户ID")
    operation_type: str = Field(..., description="操作类型：ocr_edit, manual_grade, ai_grade, score_edit")
    old_value: Optional[str] = Field(default=None, description="旧值")
    new_value: Optional[str] = Field(default=None, description="新值")
    old_score: Optional[float] = Field(default=None, description="旧分数")
    new_score: Optional[float] = Field(default=None, description="新分数")
    operation_timestamp: Optional[datetime] = Field(default=None, description="操作时间")


class GradeScore(BaseModel):
    """
    单题评分结果，仅包含题号、分数和评语。
    用于评分引擎的原始输出。
    """
    question_id: int
    score: float
    grader_comment: Optional[str] = None


@dataclass
class UIConfig:
    """UI 配置类，集中管理可调布局与样式参数"""

    # 文本区域高度
    ocr_result_height: int = 350
    question_content_height: int = 120
    explanation_height: int = 120
    ocr_display_height: int = 300
    content_preview_height: int = 350

    # 图片显示
    fill_blank_image_width: int = 400
    subjective_image_max_width: int = 500
    logo_use_container_width: bool = True

    # 列布局
    question_editor_content_ratio: float = 0.85
    question_editor_button_ratio: float = 0.15
    question_editor_main_ratio: int = 2
    question_editor_settings_ratio: int = 1
    title_delete_ratio: float = 0.9
    delete_button_ratio: float = 0.1

    # 坐标输入列
    coordinate_columns: int = 4

    @classmethod
    def from_env(cls) -> "UIConfig":
        """环境变量读取，允许通过 .env 或系统环境覆盖默认 UI 参数"""
        def _env_int(name: str, default: int) -> int:
            return int(os.getenv(name, default))

        def _env_float(name: str, default: float) -> float:
            return float(os.getenv(name, default))

        def _env_bool(name: str, default: bool) -> bool:
            return os.getenv(name, str(default)).lower() == "true"

        return cls(
            ocr_result_height=_env_int("UI_OCR_RESULT_HEIGHT", 350),
            question_content_height=_env_int("UI_QUESTION_CONTENT_HEIGHT", 120),
            explanation_height=_env_int("UI_EXPLANATION_HEIGHT", 120),
            ocr_display_height=_env_int("UI_OCR_DISPLAY_HEIGHT", 300),
            content_preview_height=_env_int("UI_CONTENT_PREVIEW_HEIGHT", 350),
            fill_blank_image_width=_env_int("UI_FILL_BLANK_IMAGE_WIDTH", 400),
            subjective_image_max_width=_env_int("UI_SUBJECTIVE_IMAGE_MAX_WIDTH", 500),
            logo_use_container_width=_env_bool("UI_LOGO_USE_CONTAINER_WIDTH", True),
            question_editor_content_ratio=_env_float("UI_QUESTION_EDITOR_CONTENT_RATIO", 0.85),
            question_editor_button_ratio=_env_float("UI_QUESTION_EDITOR_BUTTON_RATIO", 0.15),
            question_editor_main_ratio=_env_int("UI_QUESTION_EDITOR_MAIN_RATIO", 2),
            question_editor_settings_ratio=_env_int("UI_QUESTION_EDITOR_SETTINGS_RATIO", 1),
            title_delete_ratio=_env_float("UI_TITLE_DELETE_RATIO", 0.9),
            delete_button_ratio=_env_float("UI_DELETE_BUTTON_RATIO", 0.1),
            coordinate_columns=_env_int("UI_COORDINATE_COLUMNS", 4),
        )




