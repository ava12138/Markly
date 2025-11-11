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
from db import upsert_ocr_result, get_unrecognized_images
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
        
    # 构建图片URL
    # 将物理路径替换为URL挂载路径
    image_url = str(image_path).replace(LOCAL_IMAGE_ROOT, "/static", 1)
    # 补全主机前缀，确保前端以完整URL加载图片
    img_base = os.getenv("FASTAPI_BASE", "http://localhost:8088")
    if image_url and image_url.startswith("/static"):
        image_url = f"{img_base}{image_url}"
    
    elapsed_time = time.time() - start_time
    logger.info(f"ID识别OCR完成，耗时: {elapsed_time:.2f}秒. 图片URL: {image_url}")
    
    return create_data_response({
        "text": text,
        "image_url": image_url
    })


@router.post("/batch", response_model=BaseResponse, summary="批量处理未识别数据")
async def batch_ocr_recognition(
    req: BatchRecognitionRequest,
    background_tasks: BackgroundTasks
):
    """
    异步批量处理指定考试的所有未识别数据。
    立即返回任务ID，实际处理在后台进行。
    Args:
        req: 包含考试ID、OCR模式和用户ID的请求
        background_tasks: FastAPI后台任务管理器
    Returns:
        立即返回任务ID，实际处理在后台进行
    """
    logger.info(f"开始异步批量OCR识别任务: 考试ID={req.exam_id}, 模式={req.mode}")
    
    # 1. 获取未识别数据
    unrecognized_images = get_unrecognized_images(req.exam_id, req.question_id)
    if not unrecognized_images:
        logger.error(f"没有找到未识别的图片")
        return create_data_response({
            "task_id": "",
            "status": "no_data",
            "message": "没有找到未识别的图片"
        })
    
    # 2. 创建任务 - 立即创建，不等待数据计算（含优先级与回调）
    task_id = task_manager.create_task(
        task_type="ocr_batch",
        total_items=len(unrecognized_images),
        user_id=req.user_id,
        exam_id=req.exam_id,
        parameters={
            "mode": req.mode,
            "batch_size": int(os.getenv("OCR_BATCH_SIZE", "8"))
        },
        priority=getattr(req, "priority", 2),
        callback_url=getattr(req, "callback_url", None)
    )

    # 3. 启动后台任务（优先使用队列，队列不可用则回退为后台任务）
    try:
        from core.task_queue import enqueue_task
        enqueue_task("ocr_batch", {
            "task_id": task_id,
            "exam_id": req.exam_id,
            "mode": req.mode,
            "user_id": req.user_id,
            "unrecognized_images": unrecognized_images,
            "batch_size": int(os.getenv("OCR_BATCH_SIZE", "8"))
        }, priority=getattr(req, "priority", 2))
    except Exception:
        # 队列不可用则使用FastAPI后台任务
        background_tasks.add_task(
            _process_ocr_batch_async,
            task_id=task_id,
            unrecognized_images=unrecognized_images,
            exam_id=req.exam_id,
            mode=req.mode,
            user_id=req.user_id
        )
    
    # 4. 立即返回，不等待后台任务启动
    logger.info(f"异步批量OCR任务已启动: task_id={task_id}")
    
    return create_data_response({
        "task_id": task_id,
        "status": "started",
        "message": "任务已启动，请通过task_id查询进度"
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
    异步处理OCR批量任务
    
    Args:
        task_id: 任务ID
        unrecognized_images: 未识别图片列表
        exam_id: 考试ID
        mode: OCR模式
        user_id: 用户ID
    """
    try:
        # 启动任务（总数已在创建时设置）
        task_manager.start_task(task_id)
        start_time = time.time()
        # 配置参数
        BATCH_SIZE = int(os.getenv("OCR_BATCH_SIZE", "8"))
        TASK_TIMEOUT = int(os.getenv("OCR_TASK_TIMEOUT", "600"))
        MAX_RETRIES = 1
        
        # 批量处理
        all_results = []
        all_errors = []
        success_count = 0
        failed_count = 0
        batch = []
        total_items = len(unrecognized_images)  # 总任务数
        completed_items = 0  # 累计完成数
        
        for item in unrecognized_images:
            
            batch.append(item)
            if len(batch) == BATCH_SIZE:
                try:
                    # 处理当前批次
                    batch_results, batch_errors, batch_success, batch_failed = _process_ocr_batch_optimized(
                        batch, exam_id, mode, user_id, TASK_TIMEOUT, MAX_RETRIES, task_id
                    )
                    all_results.extend(batch_results)
                    all_errors.extend(batch_errors)
                    success_count += batch_success
                    failed_count += batch_failed
                    completed_items += len(batch)  # 更新累计完成数
                    
                    # 更新进度
                    task_manager.update_progress(task_id, len(batch), batch_success, batch_failed)
                    
                    logger.info(f"批次处理完成: 本批成功 {batch_success} 条, 失败 {batch_failed} 条 | 累计完成 {completed_items}/{total_items} 条 (成功 {success_count} 条, 失败 {failed_count} 条)")
                    
                except Exception as e:
                    logger.error(f"处理批次时出错: {str(e)}")
                    all_errors.append(f"处理批次时出错: {str(e)}")
                    failed_count += len(batch)
                    completed_items += len(batch)  # 更新累计完成数
                    task_manager.update_progress(task_id, len(batch), 0, len(batch))
                batch = []
        
        # 处理剩余不足BATCH_SIZE的
        if batch:
            try:
                batch_results, batch_errors, batch_success, batch_failed = _process_ocr_batch_optimized(
                    batch, exam_id, mode, user_id, TASK_TIMEOUT, MAX_RETRIES, task_id
                )
                all_results.extend(batch_results)
                all_errors.extend(batch_errors)
                success_count += batch_success
                failed_count += batch_failed
                completed_items += len(batch)  # 更新累计完成数
                
                # 更新进度
                task_manager.update_progress(task_id, len(batch), batch_success, batch_failed)
                
                logger.info(f"最后批次处理完成: 本批成功 {batch_success} 条, 失败 {batch_failed} 条 | 累计完成 {completed_items}/{total_items} 条 (成功 {success_count} 条, 失败 {failed_count} 条)")
                
            except Exception as e:
                logger.error(f"处理最后批次时出错: {str(e)}")
                all_errors.append(f"处理最后批次时出错: {str(e)}")
                failed_count += len(batch)
                completed_items += len(batch)  # 更新累计完成数
                task_manager.update_progress(task_id, len(batch), 0, len(batch))

        finish_time = time.time()
        logger.info(f"异步批量OCR识别完成: task_id={task_id}, 成功 {success_count} 条, 失败 {failed_count} 条, 耗时 {finish_time - start_time:.2f}秒")
        
    except Exception as e:
        error_msg = f"异步批量OCR识别任务失败: {str(e)}"
        logger.error(error_msg)
        task_manager.mark_task_failed(task_id, error_msg)


def _process_ocr_batch_optimized(
    batch: List[Dict[str, Any]], 
    exam_id: str, 
    mode: str, 
    user_id: int,
    timeout: int,
    max_retries: int,
    task_id: str = None
) -> tuple[List[Dict], List[str], int, int]:
    """
    优化的批处理OCR处理函数，使用真正的批处理推理
    
    Returns:
        (results, errors, success_count, failed_count)
    """
    results = []
    errors = []
    success_count = 0
    failed_count = 0
    
    # 准备批量数据
    images = []
    question_types = []
    item_info = []  # 保存每个item的信息用于结果映射
    
    for item in batch:
        student_id = item['student_id']
        question_id = item['question_id']
        full_path = item['full_path']
        question_type = item['question_type']
        
        # 检查图片文件
        img_path = Path(full_path)
        if not img_path.exists():
            logger.warning(f"图片文件不存在: {full_path}")
            errors.append(f"学生{student_id}-题目{question_id}: 图片文件不存在")
            failed_count += 1
            continue
        
        # 检查图片大小
        file_size = img_path.stat().st_size / (1024 * 1024)  # MB
        if file_size > 10:  # 大于10MB的图片
            logger.warning(f"图片文件过大: {file_size:.2f}MB - {full_path}")
        
        try:
            # 读取图片数据
            with open(img_path, 'rb') as f:
                img_bytes = f.read()
            
            image = Image.open(BytesIO(img_bytes))
            images.append(image)
            question_types.append(question_type)
            item_info.append({
                'student_id': student_id,
                'question_id': question_id,
                'question_type': question_type
            })
            
        except Exception as e:
            logger.error(f"处理图片失败: 学生 {student_id}, 题目 {question_id}, 错误: {e}")
            errors.append(f"学生{student_id}-题目{question_id}: 图片处理失败")
            failed_count += 1
    
    if not images:
        return results, errors, success_count, failed_count
    
    # 批量OCR识别
    try:
        from concurrent.futures import ThreadPoolExecutor
        
        def execute_batch_ocr_task():
            # 强制使用本地批量识别
            return perform_ocr_batch(images, "local", question_types=question_types, task_id=task_id)
        
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(execute_batch_ocr_task)
            try:
                batch_texts = future.result(timeout=timeout)
            except TimeoutError:
                raise TimeoutError(f"批量任务超时 ({timeout}秒)")
        
        # 处理批量识别结果
        for i, (text, info) in enumerate(zip(batch_texts, item_info)):
            try:
                result = OcrResult(
                    exam_id=exam_id,
                    student_id=info['student_id'],
                    question_id=info['question_id'],
                    recognized_text=text,
                )
                upsert_ocr_result(result, user_id=user_id)
                
                results.append({
                    "student_id": info['student_id'],
                    "question_id": info['question_id'],
                    "recognized_text": text[:50] + "..." if len(text) > 50 else text
                })
                
                logger.info(f"✓ OCR识别完成: 学生 {info['student_id']}, 题目 {info['question_id']}, 文本={text[:50]}{'...' if len(text) > 50 else ''}")
                success_count += 1
                
            except Exception as db_exc:
                logger.error(f"批量OCR识别后写入数据库失败: {db_exc}", exc_info=True)
                errors.append(f"学生{info['student_id']}-题目{info['question_id']}: DB写入失败")
                failed_count += 1
                
    except Exception as e:
        logger.error(f"批量OCR识别失败: {e}")
        errors.append(f"批量OCR识别失败: {str(e)}")
        failed_count += len(images)
    
    return results, errors, success_count, failed_count