from __future__ import annotations

"""backend.schemas
后端 FastAPI 层专用的请求 / 响应 Pydantic 模型，与 core.schemas 解耦。
"""

from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field

from schemas import ExamPaper
from .error_codes import ErrorCodes, ErrorMessages, create_error_response, create_success_response


# ===== 统一响应格式 =====

class BaseResponse(BaseModel):
    """统一的API响应格式"""
    data: Dict[str, Any] = Field(..., description="响应数据")
    errCode: Optional[str] = Field(None, description="错误码")
    errMsg: Optional[str] = Field(None, description="错误信息")


class SuccessResponse(BaseResponse):
    """成功响应的便捷类"""
    def __init__(self, data: Dict[str, Any], **kwargs):
        super().__init__(data=data, errCode=None, errMsg=None, **kwargs)


class ErrorResponse(BaseResponse):
    """错误响应的便捷类"""
    def __init__(self, errCode: str, errMsg: str, data: Optional[Dict[str, Any]] = None, **kwargs):
        super().__init__(
            data=data or {},
            errCode=errCode,
            errMsg=errMsg,
            **kwargs
        )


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
    question_id: Optional[int] = None  # 可选的题目ID筛选参数
    use_multi_agent: bool = False  # 是否启用多智能体深度阅卷
    priority: int = Field(2, ge=1, le=3, description="任务优先级：1高 2中 3低")
    callback_url: Optional[str] = Field(None, description="任务完成回调URL")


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


class BatchRecognitionRequest(BaseModel):
    """批量处理未识别数据的请求模型"""
    exam_id: str
    mode: str = "local"
    question_id: Optional[int] = None  # 可选的题目ID筛选参数
    user_id: Optional[int] = None  # 操作用户ID，用于记录历史
    priority: int = Field(2, ge=1, le=3, description="任务优先级：1高 2中 3低")
    callback_url: Optional[str] = Field(None, description="任务完成回调URL")

class UpdateQuestionAnswerRequest(BaseModel):
    """更新单个题目标准答案的请求模型"""
    answer: str = Field(..., description="标准答案内容")
    explanation: Optional[str] = Field(None, description="解析内容（可选）")

class BatchUpdateAnswersRequest(BaseModel):
    """批量更新题目标准答案的请求模型"""
    answers: List[Dict[str, Any]] = Field(..., description="答案列表，每个包含question_id、answer和可选的explanation字段")
    user_id: Optional[int] = None  # 操作用户ID，用于记录历史
    question_id: Optional[int] = None  # 可选的题目ID筛选参数


class RecognitionItem(BaseModel):
    """单个OCR识别结果"""
    student_id: int
    question_id: int
    recognized_text: str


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
    image_url: Optional[str] = None


class StudentAnswerResult(BaseModel):
    student_id: int
    secret_code: str
    recognized_text: Optional[str] = None
    score: Optional[float] = None
    grader_comment: Optional[str] = None
    image_url: Optional[str] = None


class PaginationInfo(BaseModel):
    current_page: int
    page_size: int
    total_records: int
    total_pages: int


class QuestionGradingResponse(BaseModel):
    exam_id: str
    question_id: int
    pagination: PaginationInfo
    answers: List[StudentAnswerResult]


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



# ===== 新增的标准化响应模型 =====

class GradingStatusResponse(BaseModel):
    """阅卷状态统计响应"""
    exam_id: str = Field(..., description="试卷ID")
    exam_name: str = Field(..., description="试卷名称")
    total_score: float = Field(..., description="试卷总分")
    student_count: int = Field(..., description="学生总数")
    graded_student_count: int = Field(..., description="已评分学生数")
    grading_completion_rate: float = Field(..., description="评分完成率")
    avg_score: float = Field(..., description="平均分")
    max_score: float = Field(..., description="最高分")
    min_score: float = Field(..., description="最低分")
    graded_count: int = Field(..., description="已评分数量")
    pass_threshold: float = Field(..., description="及格分数线")
    pass_count: int = Field(..., description="及格人数")
    pass_rate: float = Field(..., description="及格率")
    score_distribution: List[Dict[str, Any]] = Field(..., description="分数分布")
    top_students: List[Dict[str, Any]] = Field(..., description="前20名学生")
    question_difficulty: List[Dict[str, Any]] = Field(..., description="题目难度分析")


class QualityComparisonFilters(BaseModel):
    """质量对比筛选条件"""
    comparison_type: Optional[str] = Field(None, description="对比类型: 'total'(总分) | 'item'(逐题) | 'all'(全部)")
    compare_flags: Optional[List[int]] = Field(None, description="对比结果标志: 0=不一致, 1=一致, 2=阈值内, 3=异常, 4=高质量, 5=奖励分")
    question_ids: Optional[List[int]] = Field(None, description="题目ID列表，仅当comparison_type为'item'时有效")
    secret_codes: Optional[List[str]] = Field(None, description="学生密号列表")
    custom_threshold: Optional[float] = Field(None, description="自定义对比阈值")


class QualityComparisonQuery(BaseModel):
    """质量对比查询参数"""
    filters: Optional[QualityComparisonFilters] = Field(None, description="筛选条件")
    page: int = Field(1, ge=1, description="页码，从1开始")
    page_size: int = Field(20, ge=1, le=100, description="每页条数，1-100")
    order_by: Optional[str] = Field("secret_code", description="排序字段: 'secret_code' | 'question_id' | 'diff_abs'")
    order_desc: bool = Field(False, description="是否降序排列")
    skip_global_stats: bool = Field(False, description="是否跳过全局统计计算（提高性能）")


class QualityComparisonItem(BaseModel):
    """质量对比单项数据"""
    exam_id: str = Field(..., description="试卷ID")
    secret_code: str = Field(..., description="学生密号")
    question_id: Optional[int] = Field(None, description="题目ID，总分对比时为None")
    manual_score: float = Field(..., description="人工评分")
    ai_score: float = Field(..., description="AI评分")
    score_diff: float = Field(..., description="分数差异(绝对值)")
    compare_flag: int = Field(..., description="对比标志: 0=不一致, 1=一致, 2=阈值内, 3=异常, 4=高质量, 5=奖励分")
    threshold: float = Field(..., description="该项的判定阈值")
    absent: Optional[bool] = Field(None, description="是否缺考，仅总分对比时有值")


class QualityComparisonStats(BaseModel):
    """质量对比全局统计"""
    total_records: int = Field(..., description="全部记录数")
    comparison_type_stats: Dict[str, Dict[str, Union[int, float]]] = Field(..., description="按对比类型分组的统计")
    flag_stats: Dict[str, int] = Field(..., description="按对比标志分组的统计（数量）")
    flag_rates: Dict[str, float] = Field(..., description="各标志的比例（百分比）")


class QualityComparisonPagination(BaseModel):
    """分页信息"""
    current_page: int = Field(..., description="当前页码")
    page_size: int = Field(..., description="每页条数")
    total_records: int = Field(..., description="符合条件的总记录数")
    total_pages: int = Field(..., description="总页数")
    has_next: bool = Field(..., description="是否有下一页")
    has_prev: bool = Field(..., description="是否有上一页")


class QualityComparisonResponse(BaseModel):
    """质量对比数据响应"""
    items: List[QualityComparisonItem] = Field(..., description="当前页的对比数据")
    pagination: QualityComparisonPagination = Field(..., description="分页信息")
    global_stats: QualityComparisonStats = Field(..., description="全局统计信息")
    filters_applied: Optional[QualityComparisonFilters] = Field(None, description="应用的筛选条件")


class ClearMismatchedResponse(BaseModel):
    """清空不一致数据响应"""
    exam_id: str = Field(..., description="试卷ID")
    affected_count: int = Field(..., description="受影响的记录数")
    message: str = Field(..., description="操作结果消息")
    filters: Dict[str, Any] = Field(..., description="筛选条件")


class StudentsByScoreRangeResponse(BaseModel):
    """分数区间学生明细响应"""
    total: int = Field(..., description="总学生数")
    students: List[Dict[str, Any]] = Field(..., description="学生列表")


class StudentCompletionStatusResponse(BaseModel):
    """学生完成状态响应"""
    success: bool = Field(..., description="操作是否成功")
    status: Dict[str, Any] = Field(..., description="完成状态数据")
    message: str = Field(..., description="响应消息")


class UpdateScoreResponse(BaseModel):
    """更新学生总分响应"""
    message: str = Field(..., description="操作结果消息")


class SingleResultResponse(BaseModel):
    """单个题目结果响应"""
    exam_id: str = Field(..., description="考试ID")
    student_id: int = Field(..., description="学生ID")
    question_id: int = Field(..., description="题目ID")
    recognized_text: Optional[str] = Field(None, description="识别文本")
    score: Optional[float] = Field(None, description="评分分数")
    grader_comment: Optional[str] = Field(None, description="评语")
    created_at: Optional[str] = Field(None, description="创建时间")
    updated_at: Optional[str] = Field(None, description="更新时间")
    image_url: Optional[str] = Field(None, description="图片URL")


class StudentResultsResponse(BaseModel):
    """学生所有题目结果响应"""
    exam_id: str = Field(..., description="考试ID")
    student_id: int = Field(..., description="学生ID")
    results: List[Dict[str, Any]] = Field(..., description="结果列表")


class UpdateOcrResponse(BaseModel):
    """更新OCR结果响应"""
    ok: bool = Field(..., description="操作是否成功")
    message: str = Field(..., description="响应消息")
    old_text: Optional[str] = Field(None, description="原文本")
    new_text: str = Field(..., description="新文本")


class UpdateGradeResponse(BaseModel):
    """更新评分结果响应"""
    ok: bool = Field(..., description="操作是否成功")
    message: str = Field(..., description="响应消息")
    old_score: Optional[float] = Field(None, description="原分数")
    new_score: float = Field(..., description="新分数")


class ManualScoreResponse(BaseModel):
    """人工分数响应"""
    manual_score: Optional[float] = Field(None, description="人工分数")


class TaskStartRequest(BaseModel):
    """任务启动请求模型"""
    task_type: str = Field(..., description="任务类型")
    exam_id: str = Field(..., description="考试ID")
    mode: str = Field(..., description="任务模式")
    user_id: Optional[int] = Field(None, description="发起任务的用户ID")
    parameters: Optional[Dict[str, Any]] = Field(None, description="任务参数")
    priority: int = Field(2, ge=1, le=3, description="优先级：1高 2中 3低")
    callback_url: Optional[str] = Field(None, description="任务完成后的回调URL")
    user_id: Optional[int] = Field(None, description="发起任务的用户ID")
    parameters: Optional[Dict[str, Any]] = Field(None, description="任务参数")
    priority: int = Field(2, ge=1, le=3, description="优先级：1高 2中 3低")
    callback_url: Optional[str] = Field(None, description="任务完成后的回调URL")


class TaskStartResponse(BaseModel):
    """任务启动响应模型"""
    task_id: str = Field(..., description="任务ID")
    status: str = Field(..., description="任务状态")
    message: str = Field(..., description="响应消息")

class TaskResponse(BaseModel):
    """任务响应模型"""
    task_id: str = Field(..., description="任务ID")
    task_type: str = Field(..., description="任务类型")
    status: str = Field(..., description="任务状态")
    total_items: int = Field(..., description="总项目数")
    completed_items: int = Field(..., description="已完成项目数")
    success_count: int = Field(..., description="成功数量")
    failed_count: int = Field(..., description="失败数量")
    start_time: float = Field(..., description="开始时间")
    end_time: Optional[float] = Field(None, description="结束时间")
    error_message: Optional[str] = Field(None, description="错误信息")
    user_id: Optional[int] = Field(None, description="用户ID")
    exam_id: Optional[str] = Field(None, description="考试ID")
    parameters: Optional[Dict[str, Any]] = Field(None, description="额外参数")
    percentage: float = Field(..., description="完成百分比")
    elapsed_time: float = Field(..., description="已用时间(秒)")
    estimated_remaining_time: float = Field(..., description="估计剩余时间(秒)")
    priority: Optional[int] = Field(None, description="优先级")
    callback_url: Optional[str] = Field(None, description="回调URL")
    priority: Optional[int] = Field(None, description="优先级")
    callback_url: Optional[str] = Field(None, description="回调URL")

class TaskListResponse(BaseModel):
    """任务列表响应模型"""
    tasks: List[TaskResponse] = Field(..., description="任务列表")
    total: int = Field(..., description="总任务数")
    page: int = Field(..., description="当前页码")
    page_size: int = Field(..., description="每页数量")
    total_pages: int = Field(..., description="总页数")

class TaskCancelResponse(BaseModel):
    """任务取消响应"""
    task_id: str = Field(..., description="任务ID")
    status: str = Field(..., description="任务状态")
    message: str = Field(..., description="响应消息")


class TaskDeleteResponse(BaseModel):
    """任务删除响应"""
    task_id: str = Field(..., description="任务ID")
    status: str = Field(..., description="任务状态")
    message: str = Field(..., description="响应消息")


class TaskPauseResponse(BaseModel):
    """任务暂停响应"""
    task_id: str = Field(..., description="任务ID")
    status: str = Field(..., description="任务状态")
    message: str = Field(..., description="响应消息")


class TaskResumeResponse(BaseModel):
    """任务恢复响应"""
    task_id: str = Field(..., description="任务ID")
    status: str = Field(..., description="任务状态")
    message: str = Field(..., description="响应消息")


class TaskCleanupResponse(BaseModel):
    """任务清理响应"""
    cleaned_count: int = Field(..., description="清理的任务数")
    message: str = Field(..., description="响应消息")


class TaskStatsResponse(BaseModel):
    """任务统计响应"""
    total_tasks: int = Field(..., description="总任务数")
    running_tasks: int = Field(..., description="运行中任务数")
    completed_tasks: int = Field(..., description="已完成任务数")
    failed_tasks: int = Field(..., description="失败任务数")
    pending_tasks: int = Field(..., description="等待中任务数")
    cancelled_tasks: int = Field(..., description="已取消任务数")
    avg_completion_time: Optional[float] = Field(None, description="平均完成时间")
    success_rate: float = Field(..., description="成功率")


# ===== 统一响应格式包装函数 =====

def create_data_response(data: Any) -> BaseResponse:
    """
    创建标准的成功响应格式
    
    Args:
        data: 要包装的数据，可以是任意类型
        
    Returns:
        BaseResponse: 统一格式的响应
    """
    # 如果data是Pydantic模型，转换为字典
    if hasattr(data, 'model_dump'):
        data_dict = data.model_dump()
    elif hasattr(data, 'dict'):  # 向后兼容旧版本
        data_dict = data.dict()
    elif isinstance(data, list):
        # 处理列表，可能包含Pydantic模型
        data_dict = []
        for item in data:
            if hasattr(item, 'model_dump'):
                data_dict.append(item.model_dump())
            elif hasattr(item, 'dict'):  # 向后兼容旧版本
                data_dict.append(item.dict())
            else:
                data_dict.append(item)
    else:
        data_dict = data
        
    return BaseResponse(
        data=data_dict if isinstance(data_dict, dict) else {"result": data_dict},
        errCode=None,
        errMsg=None
    )


def create_list_response(items: List[Any], list_key: str = "items") -> BaseResponse:
    """
    创建列表数据的标准响应格式
    
    Args:
        items: 列表数据
        list_key: 列表在data中的键名
        
    Returns:
        BaseResponse: 统一格式的响应
    """
    # 处理列表中的Pydantic模型
    processed_items = []
    for item in items:
        if hasattr(item, 'model_dump'):
            processed_items.append(item.model_dump())
        elif hasattr(item, 'dict'):  # 向后兼容旧版本
            processed_items.append(item.dict())
        else:
            processed_items.append(item)
    
    return BaseResponse(
        data={list_key: processed_items},
        errCode=None,
        errMsg=None
    )


def create_error_response_pydantic(error_code: str, custom_message: str = None) -> BaseResponse:
    """
    创建标准的Pydantic错误响应
    
    Args:
        error_code: 错误码
        custom_message: 自定义错误信息，如果不提供则使用默认信息
        
    Returns:
        BaseResponse: 统一格式的错误响应
    """
    message = custom_message or ErrorMessages.get_message(error_code)
    return BaseResponse(
        data={},
        errCode=error_code,
        errMsg=message
    )


def create_message_response(message: str) -> BaseResponse:
    """
    创建标准的消息响应格式
    
    Args:
        message: 响应消息
        
    Returns:
        BaseResponse: 统一格式的响应
    """
    return BaseResponse(
        data={"message": message},
        errCode=None,
        errMsg=None
    )


