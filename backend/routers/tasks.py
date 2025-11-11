"""
任务管理路由
提供任务创建、状态查询、进度监控等功能
"""
from __future__ import annotations

import logging
from fastapi import APIRouter, HTTPException, Depends, Query
from typing import Optional

from backend.deps import require_authenticated_user
from backend.schemas import (
    TaskStartRequest,
    TaskResponse,
    TaskListResponse,
    TaskCancelResponse,
    TaskDeleteResponse,
    TaskPauseResponse,
    TaskResumeResponse,
    TaskCleanupResponse,
    TaskStatsResponse,
    BaseResponse,
    ErrorResponse,
    create_data_response,
    create_error_response_pydantic
)
from backend.error_codes import ErrorCodes, ErrorMessages
from schemas import User
from core.task_manager import task_manager   

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/tasks",
    tags=["任务管理"],
)

# ===== API 端点 =====

@router.post("/", response_model=BaseResponse, summary="创建新任务")
async def create_task(req: TaskStartRequest) -> BaseResponse:
    """
    创建新的后台任务
    
    Args:
        req: 任务创建请求
        
    Returns:
        标准化的任务响应
    """
    try:
        # 使用task_manager创建任务
        task_id = task_manager.create_task(
            task_type=req.task_type,
            total_items=0,  # 初始为0，后续更新
            user_id=req.user_id,
            exam_id=req.exam_id,
            parameters=req.parameters,
            priority=req.priority,
            callback_url=req.callback_url
        )
        
        # 获取任务状态
        task_info = task_manager.get_progress(task_id)
        if not task_info:
            logger.error(f"任务创建后无法获取状态: task_id={task_id}")
            raise HTTPException(status_code=500, detail="任务创建失败")
        
        task_response = TaskResponse(**task_info)
        return create_data_response(task_response)
        
    except Exception as e:
        logger.error(f"创建任务失败: {e}")
        raise HTTPException(status_code=500, detail=f"创建任务失败: {str(e)}")


@router.get("/{task_id}", response_model=BaseResponse, summary="获取任务状态")
async def get_task_status(task_id: str) -> BaseResponse:
    """
    获取指定任务的当前状态
    
    Args:
        task_id: 任务ID
        
    Returns:
        标准化的任务响应
    """
    try:
        task_info = task_manager.get_progress(task_id)
        if not task_info:
            logger.error(f"任务不存在: task_id={task_id}")
            return create_error_response_pydantic(ErrorCodes.TASK_NOT_FOUND)
        
        task_response = TaskResponse(**task_info)
        return create_data_response(task_response)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取任务状态失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取任务状态失败: {str(e)}")


@router.get("/{task_id}/progress", response_model=BaseResponse, summary="获取任务进度")
async def get_task_progress(task_id: str) -> BaseResponse:
    """
    获取指定任务的详细进度信息
    
    Args:
        task_id: 任务ID
        
    Returns:
        标准化的任务响应
    """
    try:
        task_info = task_manager.get_progress(task_id)
        if not task_info:
            logger.error(f"任务不存在: task_id={task_id}")
            return create_error_response_pydantic(ErrorCodes.TASK_NOT_FOUND)
        
        task_response = TaskResponse(**task_info)
        return create_data_response(task_response)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取任务进度失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取任务进度失败: {str(e)}")


@router.delete("/{task_id}", response_model=BaseResponse, summary="取消任务")
async def cancel_task(task_id: str, force: bool = False) -> BaseResponse:
    """
    取消指定任务
    
    Args:
        task_id: 任务ID
        force: 是否强制取消（可选）
        
    Returns:
        标准化的取消结果响应
    """
    try:
        # 检查任务是否存在
        task_info = task_manager.get_progress(task_id)
        if not task_info:
            logger.error(f"任务不存在: task_id={task_id}")
            return create_error_response_pydantic(ErrorCodes.TASK_NOT_FOUND)
        
        # 根据任务状态选择取消方式
        if force and task_info.get("status") == "running":
            # 强制停止正在运行的任务
            success = task_manager.force_stop_task(task_id)
            if success:
                cancel_response = TaskCancelResponse(
                task_id=task_id,
                status="cancelled",
                message="任务已强制停止"
            )
                return create_data_response(cancel_response)
            else:
                logger.error(f"无法强制停止任务: task_id={task_id}, status={task_info['status']}")
                return create_error_response_pydantic(ErrorCodes.TASK_INVALID_OPERATION, "无法强制停止任务")
        else:
            # 普通取消
            task_manager.cancel_task(task_id)
            cancel_response = TaskCancelResponse(
                task_id=task_id,
                status="cancelled",
                message="任务已取消"
            )
            return create_data_response(cancel_response)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"取消任务失败: {e}")
        raise HTTPException(status_code=500, detail=f"取消任务失败: {str(e)}")

@router.delete("/{task_id}/delete", response_model=BaseResponse, summary="删除任务")
async def delete_task(task_id: str) -> BaseResponse:
    """
    删除指定任务（从任务管理器中完全移除）
    
    Args:
        task_id: 任务ID
        
    Returns:
        标准化的删除结果响应
    """
    try:
        # 检查任务是否存在
        task_info = task_manager.get_progress(task_id)
        if not task_info:
            logger.error(f"任务不存在: task_id={task_id}")
            return create_error_response_pydantic(ErrorCodes.TASK_NOT_FOUND)
        
        # 删除任务
        success = task_manager.delete_task(task_id)
        if success:
            delete_response = TaskDeleteResponse(
            task_id=task_id,
            status="deleted",
            message="任务已删除"
        )
            return create_data_response(delete_response)
        else:
            raise HTTPException(status_code=400, detail="无法删除任务")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除任务失败: {e}")
        raise HTTPException(status_code=500, detail=f"删除任务失败: {str(e)}")

@router.post("/{task_id}/pause", response_model=BaseResponse, summary="暂停任务")
async def pause_task(task_id: str) -> BaseResponse:
    """
    暂停指定任务
    
    Args:
        task_id: 任务ID
        
    Returns:
        标准化的暂停结果响应
    """
    try:
        # 检查任务是否存在
        task_info = task_manager.get_progress(task_id)
        if not task_info:
            logger.error(f"任务不存在: task_id={task_id}")
            return create_error_response_pydantic(ErrorCodes.TASK_NOT_FOUND)
        
        # 暂停任务
        task_manager.pause_task(task_id)
        
        pause_response = TaskPauseResponse(
            task_id=task_id,
            status="paused",
            message="任务已暂停"
        )
        return create_data_response(pause_response)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"暂停任务失败: {e}")
        raise HTTPException(status_code=500, detail=f"暂停任务失败: {str(e)}")

@router.post("/{task_id}/resume", response_model=BaseResponse, summary="恢复任务")
async def resume_task(task_id: str) -> BaseResponse:
    """
    恢复指定任务
    
    Args:
        task_id: 任务ID
        
    Returns:
        标准化的恢复结果响应
    """
    try:
        # 检查任务是否存在
        task_info = task_manager.get_progress(task_id)
        if not task_info:
            logger.error(f"任务不存在: task_id={task_id}")
            return create_error_response_pydantic(ErrorCodes.TASK_NOT_FOUND)
        
        # 恢复任务
        task_manager.resume_task(task_id)
        
        resume_response = TaskResumeResponse(
            task_id=task_id,
            status="running",
            message="任务已恢复"
        )
        return create_data_response(resume_response)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"恢复任务失败: {e}")
        raise HTTPException(status_code=500, detail=f"恢复任务失败: {str(e)}")


@router.get("/", response_model=BaseResponse, summary="获取任务列表")
async def list_tasks(
    status: Optional[str] = None,
    task_type: Optional[str] = None,
    limit: int = 50,
    offset: int = 0
) -> BaseResponse:
    """
    获取任务列表，支持筛选和分页
    
    Args:
        status: 任务状态筛选（可选）
        task_type: 任务类型筛选（可选）
        limit: 返回数量限制
        offset: 偏移量
        
    Returns:
        标准化的任务列表响应
    """
    try:
        # 从task_manager获取所有任务
        all_tasks = task_manager.get_all_tasks()
        
        # 转换为列表并应用筛选
        task_list = []
        for task_id, task_info in all_tasks.items():
            # 状态筛选
            if status and task_info.get("status") != status:
                continue
            # 类型筛选
            if task_type and task_info.get("task_type") != task_type:
                continue
            task_list.append(task_info)
        
        # 排序（按开始时间降序）
        task_list.sort(key=lambda x: x.get("start_time", 0), reverse=True)
        
        # 分页
        total = len(task_list)
        start_idx = offset
        end_idx = offset + limit
        paginated_tasks = task_list[start_idx:end_idx]
        
        # 转换为TaskResponse
        task_responses = [TaskResponse(**task) for task in paginated_tasks]
        
        # 计算分页信息
        page = (offset // limit) + 1
        total_pages = (total + limit - 1) // limit
        
        list_response = TaskListResponse(
            tasks=task_responses,
            total=total,
            page=page,
            page_size=limit,
            total_pages=total_pages
        )
        return create_data_response(list_response)
        
    except Exception as e:
        logger.error(f"获取任务列表失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取任务列表失败: {str(e)}")


@router.delete("/", response_model=BaseResponse, summary="清理已完成任务")
async def cleanup_completed_tasks() -> BaseResponse:
    """
    清理所有已完成的任务
    
    Returns:
        标准化的清理结果响应
    """
    try:
        # 手动清理旧任务
        task_manager.cleanup_old_tasks()
        
        # 计算已完成的任务数量
        all_tasks = task_manager.get_all_tasks()
        completed_count = sum(1 for task in all_tasks.values() 
                            if task.get("status") in ["completed", "failed", "cancelled"])
        
        cleanup_response = TaskCleanupResponse(
            cleaned_count=completed_count,
            message=f"成功清理任务，当前已完成任务数: {completed_count}"
        )
        return create_data_response(cleanup_response)
        
    except Exception as e:
        logger.error(f"清理已完成任务失败: {e}")
        cleanup_response = TaskCleanupResponse(
            cleaned_count=0,
            message=f"清理失败: {e}"
        )
        return create_data_response(cleanup_response)


@router.delete("/cleanup/invalid", response_model=BaseResponse, summary="清理无效任务")
async def cleanup_invalid_tasks(max_pending_time: int = 300) -> BaseResponse:
    """
    清理无效任务（如长时间处于pending状态的任务）
    
    Args:
        max_pending_time: 最大pending时间（秒）
        
    Returns:
        标准化的清理结果响应
    """
    try:
        cleaned_count = task_manager.cleanup_invalid_tasks(max_pending_time)
        cleanup_response = TaskCleanupResponse(
            cleaned_count=cleaned_count,
            message=f"成功清理 {cleaned_count} 个无效任务"
        )
        return create_data_response(cleanup_response)
        
    except Exception as e:
        logger.error(f"清理无效任务失败: {e}")
        cleanup_response = TaskCleanupResponse(
            cleaned_count=0,
            message=f"清理失败: {e}"
        )
        return create_data_response(cleanup_response)


@router.get("/stats/overview", response_model=BaseResponse, summary="获取任务统计概览")
async def get_task_stats() -> BaseResponse:
    """
    获取任务统计概览信息
    
    Returns:
        标准化的任务统计响应
    """
    try:
        stats = task_manager.get_stats()
        
        # 计算额外统计信息
        all_tasks = task_manager.get_all_tasks()
        if all_tasks:
            # 计算平均完成时间
            completed_tasks = [t for t in all_tasks.values() 
                             if t.get("status") == "completed" and t.get("elapsed_time")]
            avg_time = (sum(t["elapsed_time"] for t in completed_tasks) / len(completed_tasks)) if completed_tasks else 0
            
            # 计算成功率
            total_finished = stats.get("completed_tasks", 0) + stats.get("failed_tasks", 0)
            success_rate = (stats.get("completed_tasks", 0) / total_finished * 100) if total_finished > 0 else 0
        else:
            avg_time = 0
            success_rate = 0
        
        stats_response = TaskStatsResponse(
            total_tasks=stats.get("total_tasks", 0),
            running_tasks=stats.get("running_tasks", 0),
            completed_tasks=stats.get("completed_tasks", 0),
            failed_tasks=stats.get("failed_tasks", 0),
            pending_tasks=stats.get("total_tasks", 0) - stats.get("running_tasks", 0) - stats.get("completed_tasks", 0) - stats.get("failed_tasks", 0) - stats.get("cancelled_tasks", 0),
            cancelled_tasks=stats.get("cancelled_tasks", 0),
            avg_completion_time=avg_time,
            success_rate=success_rate
        )
        return create_data_response(stats_response)
        
    except Exception as e:
        logger.error(f"获取任务统计失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取任务统计失败: {str(e)}")