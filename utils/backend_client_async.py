from __future__ import annotations

"""utils.backend_client_async
FastAPI 后端的异步客户端，基于 httpx.AsyncClient。
后续 Streamlit 代码可使用 `await` / `asyncio.gather` 并行请求，减少阻塞。
"""

import os
from typing import List, Dict, Any, Optional

import httpx
from dotenv import load_dotenv  # 新增: 读取 .env 文件

from utils.image_utils import bytes_to_base64

# 在读取环境变量前加载 .env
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
    "async_ocr",
    "async_grade",
    "async_get_student_results",
    "async_list_exams",
    "async_list_students",
    "async_list_images",
    "async_get_exam_detail",
    "async_list_images_by_student",
]


# ---------------------------------------------------------------------------
# 通用 AsyncClient 工厂
# ---------------------------------------------------------------------------

def _get_client() -> httpx.AsyncClient:
    """创建带有默认超时时间的 AsyncClient。"""
    return httpx.AsyncClient(timeout=TIMEOUT)


# ---------------------------------------------------------------------------
# OCR & 阅卷
# ---------------------------------------------------------------------------

async def async_ocr(
    img_bytes: bytes,
    *,
    exam_id: str,
    student_id: int,
    question_id: int,
    mode: str = "local",
    question_type: str | None = None,
) -> str:
    """异步调用 /ocr 端点，返回识别文本。"""
    data: Dict[str, Any] = {
        "exam_id": exam_id,
        "student_id": student_id,
        "question_id": question_id,
        "mode": mode,
        "image_b64": bytes_to_base64(img_bytes),
    }
    if question_type:
        data["question_type"] = question_type

    async with _get_client() as client:
        resp = await client.post(OCR_ENDPOINT, data=data)
        resp.raise_for_status()
        return resp.json()["text"]


async def async_grade(
    *,
    exam_id: str,
    student_id: int,
    answers: List[Dict[str, Any]],
    mode: str = "local",
) -> List[Dict[str, Any]]:
    """异步调用 /grade 端点，返回评分结果列表。"""
    payload = {
        "exam_id": exam_id,
        "student_id": student_id,
        "answers": answers,
        "mode": mode,
    }
    async with _get_client() as client:
        resp = await client.post(GRADE_ENDPOINT, json=payload)
        resp.raise_for_status()
        return resp.json()["results"]


# ---------------------------------------------------------------------------
# 结果查询 / 图像 / 试卷 / 学生
# ---------------------------------------------------------------------------

async def async_get_student_results(exam_id: str, student_id: int):
    async with _get_client() as client:
        resp = await client.get(f"{RESULTS_ENDPOINT}{exam_id}/{student_id}")
        resp.raise_for_status()
        return resp.json()["results"]


async def async_list_exams() -> List[Dict[str, Any]]:
    async with _get_client() as client:
        resp = await client.get(EXAMS_ENDPOINT)
        resp.raise_for_status()
        return resp.json().get("exams", [])


async def async_list_students(exam_id: str, *, limit: Optional[int] = None):
    params = {"limit": limit} if limit is not None else None
    async with _get_client() as client:
        resp = await client.get(f"{STUDENTS_ENDPOINT}{exam_id}", params=params)
        resp.raise_for_status()
        return resp.json().get("students", [])


async def async_list_images(exam_id: str):
    async with _get_client() as client:
        resp = await client.get(f"{IMAGES_ENDPOINT}{exam_id}")
        resp.raise_for_status()
        return resp.json().get("images", [])


async def async_get_exam_detail(exam_id: str):
    async with _get_client() as client:
        resp = await client.get(f"{EXAMS_ENDPOINT}{exam_id}")
        resp.raise_for_status()
        return resp.json()


async def async_list_images_by_student(exam_id: str, student_id: int, question_id: int | None = None):
    url = f"{IMAGES_ENDPOINT}{exam_id}/{student_id}"
    params = {"question_id": question_id} if question_id is not None else None
    async with _get_client() as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        return resp.json().get("images", []) 