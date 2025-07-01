"""
数据模型定义
定义系统中使用的所有数据结构
"""
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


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




