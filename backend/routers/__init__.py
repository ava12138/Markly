from fastapi import APIRouter

from .auth import router as auth_router
from .users import router as users_router
from .exams import router as exams_router
from .students import router as students_router
from .images import router as images_router
from .results import router as results_router
from .ocr import router as ocr_router
from .grade import router as grade_router
from .stats import router as stats_router
from .config import router as config_router
from .control import router as control_router

# The __all__ variable is not strictly necessary for FastAPI,
# but it's good practice for package-level exports.
__all__ = [
    "auth_router",
    "users_router",
    "exams_router",
    "students_router",
    "images_router",
    "results_router",
    "ocr_router",
    "grade_router",
    "stats_router",
    "config_router",
    "control_router",
] 