from __future__ import annotations

import logging
import os
from fastapi import APIRouter, HTTPException, Depends, Body
from typing import Optional

from db import (
    get_result,
    get_results_by_student,
    get_results_by_question,
    upsert_ocr_result,
    record_grading_operation,
    get_manual_score_for_student_question,
    upsert_grade_result,
)
from backend.deps import require_authenticated_user
from backend.schemas import (
    SingleResultResponse,
    StudentResultsResponse,
    QuestionGradingResponse,
    StudentAnswerResult,
    PaginationInfo,
    UpdateOcrResponse,
    UpdateGradeResponse,
    ManualScoreResponse,
    BaseResponse,
    ErrorResponse,
    create_data_response,
    create_error_response_pydantic,
    QualityComparisonFilters
)
from backend.error_codes import ErrorCodes, ErrorMessages
from schemas import User, OcrResult
from core.image_manager import ImageManager
logger = logging.getLogger(__name__)

# 加载环境变量并规范化本地图片根路径
from dotenv import load_dotenv
load_dotenv()
LOCAL_IMAGE_ROOT = os.getenv("LOCAL_IMAGE_ROOT")
if not LOCAL_IMAGE_ROOT:
    logger.warning("环境变量 LOCAL_IMAGE_ROOT 未设置，使用默认值 '/data/lzx/images'")
    LOCAL_IMAGE_ROOT = "/data/lzx/images"
LOCAL_IMAGE_ROOT = LOCAL_IMAGE_ROOT.rstrip("/")

router = APIRouter(
    prefix="/results",
    tags=["结果管理"],
)

# ===== API 端点 =====
@router.get("/{exam_id}/questions/{question_id}", response_model=BaseResponse, summary="分页获取单个题目的所有学生作答")
async def get_results_by_question_endpoint(
    exam_id: str, 
    question_id: int, 
    page: int = 1, 
    page_size: int = 50,
    score: Optional[float] = None,
    text_filter: Optional[str] = None
):
    """
    分页获取单个题目的所有学生作答情况，用于按题阅卷。
    
    Args:
        exam_id: 考试ID
        question_id: 题目ID
        page: 页码，从1开始
        page_size: 每页数量
        score: 可选的分数筛选条件，如果提供则只返回该分数的结果
        text_filter: 可选的识别文本模糊筛选，按 recognized_text 进行 LIKE 匹配
    """
    import math
    import os
    from core.image_manager import ImageManager

    # 1. 从数据库获取分页数据和总数
    results, total_records = get_results_by_question(exam_id, question_id, page, page_size, score, text_filter)

    if not results:
        # 即使没有结果，也返回正确的分页结构
        pagination = PaginationInfo(
            current_page=page,
            page_size=page_size,
            total_records=0,
            total_pages=0
        )
        response_data = QuestionGradingResponse(
            exam_id=exam_id,
            question_id=question_id,
            pagination=pagination,
            answers=[]
        )
        return create_data_response(response_data)

    # --- 性能优化：批量获取图片URL ---
    # 2. 收集当前页所有学生ID
    student_ids = [item.get("student_id") for item in results if item.get("student_id")]

    # 3. 单次调用批量获取图片路径
    image_path_map = {}
    if student_ids:
        image_path_map = ImageManager.batch_assign_images_to_question(
            exam_id, question_id, student_ids
        )
    # 4. 为当前页的数据添加 image_url
    answer_results = []
    img_base = os.getenv("FASTAPI_BASE", "http://localhost:8088")
    for item in results:
        student_id = item.get("student_id")
        image_path = image_path_map.get(student_id)  # 从map中高效获取

        image_url = None
        if image_path and image_path.exists():
            relative_path = str(image_path).replace(LOCAL_IMAGE_ROOT, "/static", 1)
            image_url = f"{img_base}{relative_path}"

        answer_results.append(
            StudentAnswerResult(
                student_id=student_id,
                secret_code=item.get("secret_code"),
                recognized_text=item.get("recognized_text"),
                score=item.get("score"),
                grader_comment=item.get("grader_comment"),
                image_url=image_url
            )
        )

    # 5. 构建分页信息
    total_pages = math.ceil(total_records / page_size)
    pagination = PaginationInfo(
        current_page=page,
        page_size=page_size,
        total_records=total_records,
        total_pages=total_pages
    )

    response_data = QuestionGradingResponse(
        exam_id=exam_id,
        question_id=question_id,
        pagination=pagination,
        answers=answer_results
    )
    return create_data_response(response_data)

@router.get("/{exam_id}/students/{student_id}", response_model=BaseResponse, summary="获取学生所有题目结果")
async def get_results_by_student_endpoint(exam_id: str, student_id: int):
    """
    获取学生所有题目的识别与评分结果
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
    """
    import os
    result = get_results_by_student(exam_id, student_id)
    if not result:
        logger.error(f"未找到学生OCR结果: exam_id={exam_id}, student_id={student_id}")
        return create_error_response_pydantic(ErrorCodes.OCR_NOT_FOUND)

    # 为每个结果添加图片URL
    for item in result:
        question_id = item.get("question_id")
        if question_id:
            image_path = ImageManager.assign_image_to_question(exam_id, student_id, question_id)
            if image_path and image_path.exists():
                item["image_url"] = str(image_path).replace(LOCAL_IMAGE_ROOT, "/static", 1)
            else:
                item["image_url"] = None
            # 为图片URL添加基础URL
            img_base = os.getenv("FASTAPI_BASE", "http://localhost:8088")
            if item["image_url"]:
                item["image_url"] = f"{img_base}{item['image_url']}"

    student_results = StudentResultsResponse(
        exam_id=exam_id,
        student_id=student_id,
        results=result
    )
    return create_data_response(student_results)

@router.get("/{exam_id}/{student_id}/{question_id}", response_model=BaseResponse, summary="获取学生单个题目结果")
async def get_single_result_by_ids(exam_id: str, student_id: int, question_id: int):
    """
    获取学生单个题目的识别与评分结果
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
        question_id: 题目ID
    """
    import os
    result = get_result(exam_id, student_id, question_id)
    if not result:
        logger.error(f"未找到OCR结果: exam_id={exam_id}, student_id={student_id}, question_id={question_id}")
        return create_error_response_pydantic(ErrorCodes.OCR_NOT_FOUND)
    image_path = ImageManager.assign_image_to_question(exam_id, student_id, question_id)
    single_result = SingleResultResponse(
        exam_id=exam_id,
        student_id=student_id,
        question_id=question_id,
        recognized_text=result.get("recognized_text"),
        score=result.get("score"),
        grader_comment=result.get("grader_comment"),
        created_at=result.get("created_at"),
        updated_at=result.get("updated_at"),
        image_url=str(image_path).replace(LOCAL_IMAGE_ROOT, "/static", 1) if image_path and image_path.exists() else None
    )
    img_base = os.getenv("FASTAPI_BASE", "http://localhost:8088")
    if single_result.image_url:
        single_result.image_url = f"{img_base}{single_result.image_url}"
    return create_data_response(single_result)


@router.patch("/ocr/{exam_id}/{student_id}/{question_id}", response_model=BaseResponse, summary="修订 OCR 文本并记录历史")
async def update_ocr_text_with_history(
    exam_id: str,
    student_id: int,
    question_id: int,
    data: dict = Body(..., description="包含修订文本和用户ID的数据"),
):
    """
    修订OCR文本并记录操作历史
    
    此函数用于人工修订OCR识别结果，会同时更新数据库并记录详细的操作历史。
    与批量识别的ocr接口不同，此接口专门用于人工干预场景。
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
        question_id: 题目ID
        data: 包含recognized_text和user_id的字典
    
    Returns:
        标准化的操作结果响应
    """
    try:
        recognized_text = data.get("recognized_text")
        user_id = data.get("user_id")
        
        if not recognized_text:
            logger.error(f"缺少recognized_text参数: exam_id={exam_id}, student_id={student_id}, question_id={question_id}")
            return create_error_response_pydantic(ErrorCodes.VALIDATION_MISSING_FIELD, "缺少recognized_text参数")
        
        if not user_id:
            logger.error(f"缺少user_id参数: exam_id={exam_id}, student_id={student_id}, question_id={question_id}")
            return create_error_response_pydantic(ErrorCodes.VALIDATION_MISSING_FIELD, "缺少user_id参数，无法记录操作历史")
        
        # 1. 获取旧值用于历史记录
        old_result = get_result(exam_id, student_id, question_id)
        old_text = old_result.get("recognized_text") if old_result else None
        
        # 2. 更新OCR结果
        upsert_ocr_result(
            OcrResult(
                exam_id=exam_id,
                student_id=student_id,
                question_id=question_id,
                recognized_text=recognized_text,
            ),
            user_id=user_id
        )
        
        # 3. 记录操作历史
        record_grading_operation(
            exam_id=exam_id,
            student_id=student_id,
            question_id=question_id,
            user_id=user_id,
            operation_type="ocr_edit",
            old_value=old_text,
            new_value=recognized_text,
            old_score=None,
            new_score=None
        )
        
        ocr_response = UpdateOcrResponse(
            ok=True,
            message="OCR文本修订成功，操作历史已记录",
            old_text=old_text,
            new_text=recognized_text
        )
        return create_data_response(ocr_response)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"修订OCR文本失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"修订OCR文本失败: {str(e)}")


@router.patch("/grade/{exam_id}/{student_id}/{question_id}", response_model=BaseResponse, summary="修订评分结果并记录历史")
async def update_grade_result_with_history(
    exam_id: str,
    student_id: int,
    question_id: int,
    data: dict = Body(..., description="包含评分结果和用户ID的数据"),
):
    """
    修订评分结果并记录操作历史
    
    此函数用于人工修订评分结果，会同时更新数据库并记录详细的操作历史。
    
    Args:
        exam_id: 考试ID
        student_id: 学生ID
        question_id: 题目ID
        data: 包含score、grader_comment和user_id的字典
    
    Returns:
        标准化的操作结果响应
    """
    try:
        score = data.get("score")
        grader_comment = data.get("grader_comment")
        user_id = data.get("user_id")
        
        if score is None:
            logger.error(f"缺少score参数: exam_id={exam_id}, student_id={student_id}, question_id={question_id}")
            return create_error_response_pydantic(ErrorCodes.VALIDATION_MISSING_FIELD, "缺少score参数")
        
        if not user_id:
            logger.error(f"缺少user_id参数: exam_id={exam_id}, student_id={student_id}, question_id={question_id}")
            return create_error_response_pydantic(ErrorCodes.VALIDATION_MISSING_FIELD, "缺少user_id参数，无法记录操作历史")
        
        # 1. 获取旧值用于历史记录
        old_result = get_result(exam_id, student_id, question_id)
        old_score = old_result.get("score") if old_result else None
        
        # 2. 更新评分结果
        from schemas import GradeResult
        grade_result = GradeResult(
            exam_id=exam_id,
            student_id=student_id,
            question_id=question_id,
            score=score,
            grader_comment=grader_comment,
        )
        upsert_grade_result(grade_result, user_id=user_id)
        
        # 3. 记录操作历史
        record_grading_operation(
            exam_id=exam_id,
            student_id=student_id,
            question_id=question_id,
            user_id=user_id,
            operation_type="grade_edit",
            old_value=str(old_score) if old_score is not None else None,
            new_value=str(score),
            old_score=old_score,
            new_score=score
        )
        
        grade_response = UpdateGradeResponse(
            ok=True,
            message="评分结果修订成功，操作历史已记录",
            old_score=old_score,
            new_score=score
        )
        return create_data_response(grade_response)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"修订评分结果失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"修订评分结果失败: {str(e)}")


@router.get("/ungraded/{exam_id}", response_model=BaseResponse, summary="获取未评分结果")
async def get_ungraded_results_endpoint(exam_id: str):
    """获取指定考试的未评分结果列表"""
    from db import get_ungraded_results
    ungraded_results = get_ungraded_results(exam_id)
    return create_data_response(ungraded_results)

@router.get("/manual-score/{exam_id}/{secret_code}/{question_id}", response_model=BaseResponse, summary="获取学生题目人工分数")
async def get_student_manual_score(exam_id: str, secret_code: str, question_id: int):
    """
    获取学生指定题目的人工评分分数
    
    Args:
        exam_id: 考试ID
        secret_code: 学生密号
        question_id: 题目ID
        
    Returns:
        标准化的人工分数响应
    """
    try:
        manual_score = get_manual_score_for_student_question(exam_id, secret_code, question_id)
        manual_score_response = ManualScoreResponse(manual_score=manual_score)
        return create_data_response(manual_score_response)
    except Exception as e:
        logger.error(f"获取学生人工分数失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取人工分数失败: {str(e)}")


@router.post("/by-comparison/{exam_id}", response_model=BaseResponse, summary="根据质检对比结果获取学生信息")
async def get_results_by_comparison(
    exam_id: str,
    filters: QualityComparisonFilters = Body(..., description="质检对比筛选条件"),
    page: int = Body(1, ge=1, description="页码，从1开始"),
    page_size: int = Body(20, ge=1, le=100, description="每页条数"),
    current_user: User = Depends(require_authenticated_user)
):
    """
    根据质检对比结果获取学生基本信息，用于质检审核页面
    详细的OCR文本、评分、图片等信息通过get_and_cache_single_result按需获取
    
    Args:
        exam_id: 考试ID
        filters: 质检对比筛选条件（类别、题号等）
        page: 页码
        page_size: 每页条数
        current_user: 当前登录用户
        
    Returns:
        符合质检对比条件的学生基本信息列表
    """
    logger.info(f"用户 {current_user.username} 请求试卷 {exam_id} 的质检对比学生信息")
    
    try:
        from db import get_results_by_compatison

        # 使用精简仓库函数，直接得到包含 student_id 的数据
        comparison_data = get_results_by_compatison(
            exam_id=exam_id,
            comparison_type=filters.comparison_type,
            compare_flags=filters.compare_flags,
            question_ids=filters.question_ids,
            secret_codes=filters.secret_codes,
            page=page,
            page_size=page_size,
            order_by="secret_code",
            order_desc=False,
        )

        # 响应结构保持一致，students 内的项仅包含必要字段
        response_data = {
            "students": comparison_data.get("items", []),
            "pagination": comparison_data.get("pagination", {}),
            "comparison_filters": filters.dict() if filters else None,
        }

        logger.info(
            f"成功获取试卷 {exam_id} 质检对比学生信息（精简版），页码={page}, 学生数={len(response_data['students'])}"
        )
        return create_data_response(response_data)

    except Exception as e:
        logger.error(f"获取质检对比学生信息失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取质检对比学生信息失败: {str(e)}")

