from fastapi import APIRouter

from .ocr import router as ocr_router
from .grade import router as grade_router
from .results import router as results_router
from .exams import router as exams_router
from .students import router as students_router
from .images import router as images_router

api_router = APIRouter()
api_router.include_router(ocr_router, prefix="/ocr", tags=["OCR"])
api_router.include_router(grade_router, prefix="/grade", tags=["Grading"])
api_router.include_router(results_router, prefix="/results", tags=["Results"])
api_router.include_router(exams_router, prefix="/exams", tags=["Exams"])
api_router.include_router(students_router, prefix="/students", tags=["Students"])
api_router.include_router(images_router, prefix="/images", tags=["Images"]) 