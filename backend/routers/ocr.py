from __future__ import annotations

import logging
import os
from io import BytesIO
from typing import List, Dict, Any
import time
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException, BackgroundTasks
from PIL import Image

logger = logging.getLogger(__name__)  # 添加logger

from core.ocr import perform_ocr, perform_ocr_batch, perform_ocr_by_ids
from core.task_manager import task_manager
from utils.image_utils import base64_to_bytes
from schemas import OcrResult
from db import upsert_ocr_result, get_unrecognized_images, get_unrecognized_count
from backend.schemas import (
    OCRRequest, 
    UpsertOcrRequest, 
    BatchRecognitionRequest, 
    BaseResponse,
    create_data_response,
    create_error_response_pydantic
)
from backend.error_codes import ErrorCodes

router = APIRouter(
    prefix="/ocr",
    tags=["OCR识别"],
)

# 加载环境变量并规范化本地图片根路径
from dotenv import load_dotenv
load_dotenv()
LOCAL_IMAGE_ROOT = os.getenv("LOCAL_IMAGE_ROOT", "/data/lzx/images").rstrip("/")

@router.post("/", response_model=BaseResponse, summary="单张图片 OCR 识别")
async def ocr_recognize(req: OCRRequest):
    """
    使用统一的OCRRequest模型处理OCR识别请求。
    保持与Grade接口一致的设计模式。
    """
    start_time = time.time()
    
    # 解码 base64 -> bytes
    try:
        img_bytes = base64_to_bytes(req.image_b64)
        image = Image.open(BytesIO(img_bytes))
    except Exception as exc:
        logger.error(f"无法解析图片: {exc}")
        return create_error_response_pydantic(
            ErrorCodes.OCR_IMAGE_INVALID,
            f"无法解析图片: {exc}"
        )

    # 强制本地模式
    text = perform_ocr(image, "local", question_type=req.question_type)
    
    elapsed_time = time.time() - start_time
    logger.info(f"单次OCR识别完成，耗时: {elapsed_time:.2f}秒")
    if not text:
        logger.error(f"OCR识别失败")
        return create_error_response_pydantic(
            ErrorCodes.OCR_RECOGNIZE_FAILED,
            f"OCR识别失败: {text}"
        )
    return create_data_response({"text": text})


@router.post("/{exam_id}/{student_id}/{question_id}", response_model=BaseResponse, summary="通过ID识别单个题目图片")
async def ocr_recognize_by_ids(exam_id: str, student_id: int, question_id: int):
    """
    根据考试、学生和题目ID，识别对应的答题卡图片。
    该接口直接读取服务器端文件，无需上传图片。
    """
    start_time = time.time()
    
    # 1. 获取图片路径
    from core.image_manager import ImageManager
    image_path = ImageManager.assign_image_to_question(exam_id, student_id, question_id)
    
    if not image_path or not image_path.exists():
        logger.error(f"无法找到图片: exam_id={exam_id}, student_id={student_id}, question_id={question_id}")
        return create_error_response_pydantic(
            ErrorCodes.IMAGE_NOT_FOUND,
            "无法找到对应的图片文件"
        )
        
    # 2. 读取图片并进行OCR
    try:
        # 强制使用本地识别流程
        text = perform_ocr_by_ids(exam_id, student_id, question_id, mode="local")
    except Exception as exc:
        logger.error(f"OCR识别过程中发生错误: {exc}", exc_info=True)
        return create_error_response_pydantic(
            ErrorCodes.OCR_RECOGNIZE_FAILED,
            f"OCR识别失败: {exc}"
        )

    if not text:
        logger.error(f"OCR识别结果为空")
        return create_error_response_pydantic(
            ErrorCodes.OCR_RECOGNIZE_FAILED,
            "OCR识别结果为空"
        )
        
    # 构建图片相对URL（同源加载）
    image_url = str(image_path).replace(LOCAL_IMAGE_ROOT, "/static", 1)
    
    elapsed_time = time.time() - start_time
    logger.info(f"ID识别OCR完成，耗时: {elapsed_time:.2f}秒. 图片URL: {image_url}")
    
    return create_data_response({
        "text": text,
        "image_url": image_url
    })


@router.post("/batch", response_model=BaseResponse, summary="批量处理未识别数据")
async def batch_ocr_recognition(req: BatchRecognitionRequest):
    """
    异步批量处理指定考试的所有未识别数据。
    立即返回任务ID，实际处理在后台进行。

    流程：
    1. 创建任务（自动写入SQLite + Redis队列）
    2. 立即返回task_id

    Args:
        req: 包含考试ID、OCR模式和用户ID的请求
    Returns:
        任务ID
    """
    logger.info(f"开始异步批量OCR识别任务: 考试ID={req.exam_id}, 模式={req.mode}")

    # 1. 获取未识别数据数量，不再读取全量数据
    unrecognized_count = get_unrecognized_count(req.exam_id, req.question_id)
    if unrecognized_count == 0:
        logger.error(f"没有找到未识别的图片")
        return create_data_response({
            "task_id": "",
            "status": "no_data",
            "message": "没有找到未识别的图片"
        })

    # 2. 创建任务 - 自动写入SQLite + Redis队列
    # 注意：只存储元数据，不存储大量任务列表（由Worker从数据库查询）
    task_id = task_manager.create_task(
        task_type="ocr_batch",
        total_items=unrecognized_count,
        user_id=req.user_id,
        exam_id=req.exam_id,
        parameters={
            "mode": req.mode,
            "batch_size": int(os.getenv("OCR_BATCH_SIZE", "8")),
            "question_id": req.question_id,
        },
        priority=getattr(req, "priority", 2),
        callback_url=getattr(req, "callback_url", None)
    )

    # 3. 立即返回，不等待后台任务
    logger.info(f"异步批量OCR任务已创建: task_id={task_id}, 等待Worker处理")

    return create_data_response({
        "task_id": task_id,
        "status": "queued",
        "message": "任务已入队，请通过task_id查询进度"
    })


@router.get("/progress/{task_id}", response_model=BaseResponse, summary="获取批量处理进度")
async def get_batch_progress(task_id: str):
    """获取批量OCR处理的进度信息"""
    progress = task_manager.get_progress(task_id)
    if not progress:
        logger.error(f"未找到任务: {task_id}")
        return create_error_response_pydantic(ErrorCodes.TASK_NOT_FOUND)
    return create_data_response(progress)


@router.put("/", response_model=BaseResponse, summary="保存OCR结果")
async def upsert_ocr_result_endpoint(req: UpsertOcrRequest):
    """
    接收OCR识别结果并写入数据库。
    这个接口专门用于初始识别后的数据持久化。
    """
    result = OcrResult(
        exam_id=req.exam_id,
        student_id=req.student_id,
        question_id=req.question_id,
        recognized_text=req.text,
    )
    try:
        upsert_ocr_result(result)
    except Exception as exc:
        logger.error("写入 OCR 结果失败: %s", exc, exc_info=True)
        return create_error_response_pydantic(
            ErrorCodes.OCR_SAVE_FAILED,
            f"写入 OCR 结果失败: {exc}"
        )
    return create_data_response({"text": req.text})

async def _process_ocr_batch_async(
    task_id: str,
    unrecognized_images: List[Dict[str, Any]],
    exam_id: str,
    mode: str,
    user_id: int
):
    """
    DEPRECATED: 此函数已迁移到独立的Worker进程中，不再从Router调用。
    保留仅用于参考，实际批处理逻辑在 workers/ocr_worker.py 中实现。
    """
    pass


def _process_ocr_batch_optimized(
    batch: List[Dict[str, Any]],
    exam_id: str,
    mode: str,
    user_id: int,
    timeout: int,
    max_retries: int,
    task_id: str = None
):
    """
    DEPRECATED: 此函数已迁移到独立的Worker进程中，不再从Router调用。
    保留仅用于参考。
    """
    pass
