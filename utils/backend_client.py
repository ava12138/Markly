from __future__ import annotations

"""utils.backend_client
FastAPI 后端的轻量客户端，供 Streamlit UI 调用。
"""

import os
from typing import List, Dict, Any
import requests
import base64
from dotenv import load_dotenv

# 在读取环境变量前加载 .env（override=True 允许运行时修改）
load_dotenv(override=True)

# ----------------------------
# 环境变量说明
#   FASTAPI_BASE / BACKEND_BASE_URL 用于内部 FastAPI 服务
#   避免与云端 DashScope/OpenAI 的 API_URL 混淆。
# ----------------------------
API_BASE = os.getenv("FASTAPI_BASE", "http://localhost:8088")
OCR_ENDPOINT = f"{API_BASE.rstrip('/')}/ocr/"
GRADE_ENDPOINT = f"{API_BASE.rstrip('/')}/grade/"
RESULTS_ENDPOINT = f"{API_BASE.rstrip('/')}/results/"
EXAMS_ENDPOINT = f"{API_BASE.rstrip('/')}/exams/"
STUDENTS_ENDPOINT = f"{API_BASE.rstrip('/')}/students/"
IMAGES_ENDPOINT = f"{API_BASE.rstrip('/')}/images/"
TIMEOUT = int(os.getenv("API_TIMEOUT", "30"))

__all__ = [
    "ocr",
    "grade",
    "get_student_results",
    "patch_ocr_text",
    "list_exams",
    "list_students",
    "list_images",
    "get_exam_detail",
    "list_images_by_student",
]


def ocr(
    img_bytes: bytes,
    *,
    exam_id: str,
    student_id: int,
    question_id: int,
    mode: str = "local",
    question_type: str | None = None,
) -> str:
    """调用 /ocr 端点，返回识别文本（使用 base64 上传）。"""
    data = {
        "exam_id": exam_id,
        "student_id": student_id,
        "question_id": question_id,
        "mode": mode,
        "image_b64": base64.b64encode(img_bytes).decode(),
    }
    if question_type:
        data["question_type"] = question_type

    resp = requests.post(OCR_ENDPOINT, data=data, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()["text"]


def grade(
    *,
    exam_id: str,
    student_id: int,
    answers: List[Dict[str, Any]],
    mode: str = "local",
) -> List[Dict[str, Any]]:
    """调用 /grade 端点，返回评分结果列表。"""
    payload = {
        "exam_id": exam_id,
        "student_id": student_id,
        "answers": answers,
        "mode": mode,
    }
    resp = requests.post(GRADE_ENDPOINT, json=payload, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()["results"]


def get_student_results(exam_id: str, student_id: int):
    resp = requests.get(f"{RESULTS_ENDPOINT}{exam_id}/{student_id}", timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()["results"]


def patch_ocr_text(exam_id: str, student_id: int, question_id: int, text: str):
    url = f"{RESULTS_ENDPOINT}ocr/{exam_id}/{student_id}/{question_id}"
    resp = requests.patch(
        url,
        json={"recognized_text": text},
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


def list_exams():
    """获取所有试卷模板列表"""
    resp = requests.get(EXAMS_ENDPOINT, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json().get("exams", [])


def list_students(exam_id: str, *, limit: int | None = None):
    """获取指定考试的学生列表。

    Args:
        exam_id: 考试 ID
        limit:   可选限制数量
    Returns:
        List[Dict]: 学生概要信息列表
    """
    params = {"limit": limit} if limit is not None else None
    resp = requests.get(f"{STUDENTS_ENDPOINT}{exam_id}", params=params, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json().get("students", [])


def list_images(exam_id: str):
    """获取指定考试的图片记录。"""
    resp = requests.get(f"{IMAGES_ENDPOINT}{exam_id}", timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json().get("images", [])


def get_exam_detail(exam_id: str):
    """获取指定考试的完整试卷模板。"""
    resp = requests.get(f"{EXAMS_ENDPOINT}{exam_id}", timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def list_images_by_student(exam_id: str, student_id: int, question_id: int | None = None):
    """按学生（可选题号）获取图片记录"""
    url = f"{IMAGES_ENDPOINT}{exam_id}/{student_id}"
    params = {"question_id": question_id} if question_id is not None else None
    resp = requests.get(url, params=params, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json().get("images", [])
