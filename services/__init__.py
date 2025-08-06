"""Services层 - 前端业务逻辑编排层
负责前端业务逻辑的编排和处理，与UI层解耦
"""

from .api_client import api_client
from .comparison_service import ComparisonService
from .ocr_service import RecognitionService
from .grading_service import GradingService
from .stats_service import StatsService
from .exam_service import ExamService
from .session_service import SessionManager
from .config_service import ConfigManager
from .auth_service import AuthManager
from .result_service import ResultService
from .task_service import TaskService

__all__ = [
    'api_client',
    'ComparisonService',
    'RecognitionService',
    'GradingService',
    'StatsService',
    'ExamService',
    'SessionManager',
    'ConfigManager',
    'AuthManager',
    'ResultService',
    'TaskService',
] 