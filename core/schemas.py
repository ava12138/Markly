"""
数据模型定义
定义系统中使用的所有数据结构
"""
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from PIL import Image


class Question(BaseModel):
    """题目数据模型"""
    id: int = Field(..., description="题目ID")
    content: str = Field(..., description="题目内容")
    standard_answer: str = Field(..., description="标准答案")
    score: float = Field(..., description="题目分值")
    explanation: Optional[str] = Field(default=None, description="主观题的评分标准或解析")
    crop_coordinates: Dict[str, int] = Field(..., description="裁剪坐标，包含x, y, width, height")
    question_type: str = Field(default="fill_blank", description="题目类型：fill_blank (填空题), subjective (主观题)")
    num_blanks: int = Field(default=1, description="题目所需答案图片的数量（例如填空题的空数）")


class ExamPaper(BaseModel):
    """试卷数据模型"""
    id: str = Field(..., description="试卷ID")
    name: str = Field(..., description="试卷名称")
    description: str = Field(default="", description="试卷描述")
    total_score: float = Field(..., description="试卷总分")
    questions: List[Question] = Field(..., description="题目列表")


class OCRResult(BaseModel):
    """OCR识别结果"""
    question_id: int = Field(..., description="题目ID")
    raw_text: str = Field(..., description="原始识别文本")
    processed_text: str = Field(..., description="后处理后的文本")
    confidence: float = Field(default=0.0, description="识别置信度")


class GradingResult(BaseModel):
    """阅卷结果"""
    question_id: int = Field(..., description="题目ID")
    student_answer: str = Field(..., description="学生答案")
    score: float = Field(..., description="得分")
    max_score: float = Field(..., description="满分")
    rationale: str = Field(..., description="评分理由")
    grader_type: str = Field(default="llm", description="评分类型：llm, manual等")


class AnswerSheetResult(BaseModel):
    """整张答题卡的处理结果"""
    paper_id: str = Field(..., description="试卷ID")
    student_id: Optional[str] = Field(default=None, description="学生ID")
    total_score: float = Field(..., description="总得分")
    max_total_score: float = Field(..., description="总满分")
    ocr_results: List[OCRResult] = Field(..., description="OCR识别结果列表")
    grading_results: List[GradingResult] = Field(..., description="阅卷结果列表")
    processing_time: float = Field(default=0.0, description="处理耗时(秒)")


class ProcessingStatus(BaseModel):
    """处理状态"""
    current_step: str = Field(..., description="当前处理步骤")
    progress: float = Field(..., description="进度百分比(0-100)")
    message: str = Field(default="", description="状态消息")
    is_completed: bool = Field(default=False, description="是否完成")
    error: Optional[str] = Field(default=None, description="错误信息") 