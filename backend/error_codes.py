"""backend.error_codes
业务错误码常量定义，供前后端保持一致的错误码规范
"""

class ErrorCodes:
    """
    业务错误码常量定义
    
    错误码规范：
    - AUTH_xxx: 认证相关错误 (001-099)
    - USER_xxx: 用户相关错误 (100-199) 
    - EXAM_xxx: 考试相关错误 (200-299)
    - OCR_xxx: OCR相关错误 (300-399)
    - GRADE_xxx: 评分相关错误 (400-499)
    - SYSTEM_xxx: 系统相关错误 (900-999)
    """
    
    # ===== 认证相关错误 (001-099) =====
    AUTH_LOGIN_FAILED = "AUTH_001"              # 用户名或密码错误
    AUTH_USER_EXISTS = "AUTH_002"               # 用户已存在
    AUTH_REGISTER_FAILED = "AUTH_003"           # 注册失败
    AUTH_SESSION_CREATE_FAILED = "AUTH_004"     # 会话创建失败
    AUTH_USER_NOT_FOUND = "AUTH_005"            # 用户不存在
    AUTH_USER_DISABLED = "AUTH_006"             # 用户已禁用
    AUTH_TOKEN_EXPIRED = "AUTH_007"             # 令牌已过期
    AUTH_TOKEN_INVALID = "AUTH_008"             # 令牌无效
    AUTH_PERMISSION_DENIED = "AUTH_009"         # 权限不足
    
    # ===== 用户相关错误 (100-199) =====
    USER_NOT_FOUND = "USER_100"                # 用户不存在
    USER_ALREADY_EXISTS = "USER_101"           # 用户已存在
    USER_INVALID_DATA = "USER_102"             # 用户数据无效
    USER_UPDATE_FAILED = "USER_103"            # 用户更新失败
    USER_DELETE_FAILED = "USER_104"            # 用户删除失败
    
    # ===== 考试相关错误 (200-299) =====
    EXAM_NOT_FOUND = "EXAM_200"                # 考试不存在
    EXAM_INVALID_DATA = "EXAM_201"             # 考试数据无效
    EXAM_CREATE_FAILED = "EXAM_202"            # 考试创建失败
    EXAM_UPDATE_FAILED = "EXAM_203"            # 考试更新失败
    EXAM_DELETE_FAILED = "EXAM_204"            # 考试删除失败
    EXAM_SAVE_FAILED = "EXAM_205"              # 考试保存失败
    
    # ===== 学生相关错误 (250-299) =====
    STUDENT_NOT_FOUND = "STUDENT_250"          # 学生不存在
    STUDENT_NO_RECORDS = "STUDENT_251"         # 学生无记录
    STUDENT_UPDATE_FAILED = "STUDENT_252"      # 学生信息更新失败
    
    # ===== OCR相关错误 (300-399) =====
    OCR_IMAGE_INVALID = "OCR_300"              # 图片无效
    OCR_RECOGNIZE_FAILED = "OCR_301"           # OCR识别失败
    OCR_SAVE_FAILED = "OCR_302"                # OCR结果保存失败
    OCR_UPDATE_FAILED = "OCR_303"              # OCR结果更新失败
    OCR_NOT_FOUND = "OCR_304"                  # OCR结果不存在
    
    # ===== 评分相关错误 (400-499) =====
    GRADE_INVALID_SCORE = "GRADE_400"          # 分数无效
    GRADE_SAVE_FAILED = "GRADE_401"            # 评分保存失败
    GRADE_UPDATE_FAILED = "GRADE_402"          # 评分更新失败
    GRADE_NOT_FOUND = "GRADE_403"              # 评分结果不存在
    GRADE_CALCULATE_FAILED = "GRADE_404"       # 评分计算失败
    GRADE_QUESTION_NOT_MATCH = "GRADE_405"     # 题目不属于该试卷
    
    # ===== 任务相关错误 (500-599) =====
    TASK_CREATE_FAILED = "TASK_500"            # 任务创建失败
    TASK_NOT_FOUND = "TASK_501"                # 任务不存在
    TASK_CANCEL_FAILED = "TASK_502"            # 任务取消失败
    TASK_DELETE_FAILED = "TASK_503"            # 任务删除失败
    TASK_PAUSE_FAILED = "TASK_504"             # 任务暂停失败
    TASK_RESUME_FAILED = "TASK_505"            # 任务恢复失败
    TASK_STATUS_FAILED = "TASK_506"            # 获取任务状态失败
    TASK_PROGRESS_FAILED = "TASK_507"          # 获取任务进度失败
    TASK_INVALID_OPERATION = "TASK_508"        # 无效的任务操作
    
    # ===== 数据验证错误 (600-699) =====
    VALIDATION_FAILED = "VALID_600"            # 数据验证失败
    VALIDATION_MISSING_FIELD = "VALID_601"     # 缺少必填字段
    VALIDATION_INVALID_FORMAT = "VALID_602"    # 格式无效
    VALIDATION_OUT_OF_RANGE = "VALID_603"      # 超出范围
    



class ErrorMessages:
    """
    错误信息模板，对应错误码的中文描述
    """
    
    ERROR_MSG_MAP = {
        # 认证相关
        ErrorCodes.AUTH_LOGIN_FAILED: "用户名或密码错误",
        ErrorCodes.AUTH_USER_EXISTS: "用户名已存在",
        ErrorCodes.AUTH_REGISTER_FAILED: "注册失败，请检查输入信息",
        ErrorCodes.AUTH_SESSION_CREATE_FAILED: "登录失败，请稍后重试",
        ErrorCodes.AUTH_USER_NOT_FOUND: "用户不存在",
        ErrorCodes.AUTH_USER_DISABLED: "用户已被禁用",
        ErrorCodes.AUTH_TOKEN_EXPIRED: "登录已过期，请重新登录",
        ErrorCodes.AUTH_TOKEN_INVALID: "登录状态无效，请重新登录",
        ErrorCodes.AUTH_PERMISSION_DENIED: "权限不足，无法执行此操作",
        
        # 用户相关
        ErrorCodes.USER_NOT_FOUND: "用户不存在",
        ErrorCodes.USER_ALREADY_EXISTS: "用户已存在",
        ErrorCodes.USER_INVALID_DATA: "用户数据格式无效",
        ErrorCodes.USER_UPDATE_FAILED: "用户信息更新失败",
        ErrorCodes.USER_DELETE_FAILED: "用户删除失败",
        
        # 考试相关
        ErrorCodes.EXAM_NOT_FOUND: "考试不存在",
        ErrorCodes.EXAM_INVALID_DATA: "考试数据格式无效",
        ErrorCodes.EXAM_CREATE_FAILED: "考试创建失败",
        ErrorCodes.EXAM_UPDATE_FAILED: "考试更新失败",
        ErrorCodes.EXAM_DELETE_FAILED: "考试删除失败",
        ErrorCodes.EXAM_SAVE_FAILED: "保存试卷失败",
        
        # 学生相关
        ErrorCodes.STUDENT_NOT_FOUND: "学生不存在",
        ErrorCodes.STUDENT_NO_RECORDS: "未找到任何学生记录",
        ErrorCodes.STUDENT_UPDATE_FAILED: "学生信息更新失败",
        
        # OCR相关
        ErrorCodes.OCR_IMAGE_INVALID: "图片格式无效或损坏",
        ErrorCodes.OCR_RECOGNIZE_FAILED: "文字识别失败",
        ErrorCodes.OCR_SAVE_FAILED: "OCR结果保存失败",
        ErrorCodes.OCR_UPDATE_FAILED: "OCR结果更新失败",
        ErrorCodes.OCR_NOT_FOUND: "OCR结果不存在",
        
        # 评分相关
        ErrorCodes.GRADE_INVALID_SCORE: "分数无效，请检查输入",
        ErrorCodes.GRADE_SAVE_FAILED: "评分结果保存失败",
        ErrorCodes.GRADE_UPDATE_FAILED: "评分结果更新失败",
        ErrorCodes.GRADE_NOT_FOUND: "评分结果不存在",
        ErrorCodes.GRADE_CALCULATE_FAILED: "评分计算失败",
        ErrorCodes.GRADE_QUESTION_NOT_MATCH: "题目不属于该试卷",
        
        # 任务相关
        ErrorCodes.TASK_CREATE_FAILED: "任务创建失败",
        ErrorCodes.TASK_NOT_FOUND: "任务不存在",
        ErrorCodes.TASK_CANCEL_FAILED: "任务取消失败",
        ErrorCodes.TASK_DELETE_FAILED: "任务删除失败",
        ErrorCodes.TASK_PAUSE_FAILED: "任务暂停失败",
        ErrorCodes.TASK_RESUME_FAILED: "任务恢复失败",
        ErrorCodes.TASK_STATUS_FAILED: "获取任务状态失败",
        ErrorCodes.TASK_PROGRESS_FAILED: "获取任务进度失败",
        ErrorCodes.TASK_INVALID_OPERATION: "无法执行该任务操作",
        
        # 数据验证
        ErrorCodes.VALIDATION_FAILED: "数据验证失败",
        ErrorCodes.VALIDATION_MISSING_FIELD: "缺少必填字段",
        ErrorCodes.VALIDATION_INVALID_FORMAT: "数据格式无效",
        ErrorCodes.VALIDATION_OUT_OF_RANGE: "数据超出有效范围",
        

    }
    
    @classmethod
    def get_message(cls, error_code: str) -> str:
        """
        根据错误码获取对应的错误信息
        
        Args:
            error_code: 错误码
            
        Returns:
            错误信息字符串
        """
        return cls.ERROR_MSG_MAP.get(error_code, "未知错误")


def create_error_response(error_code: str, custom_message: str = None) -> dict:
    """
    创建标准错误响应
    
    Args:
        error_code: 错误码
        custom_message: 自定义错误信息，如果不提供则使用默认信息
        
    Returns:
        标准格式的错误响应字典
    """
    message = custom_message or ErrorMessages.get_message(error_code)
    return {
        "data": {},
        "errCode": error_code,
        "errMsg": message
    }


def create_success_response(data: dict) -> dict:
    """
    创建标准成功响应
    
    Args:
        data: 响应数据
        
    Returns:
        标准格式的成功响应字典
    """
    return {
        "data": data,
        "errCode": None,
        "errMsg": None
    }