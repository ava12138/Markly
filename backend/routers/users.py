"""backend.routers.users
用户管理相关路由：用户列表、用户信息管理等
"""
from __future__ import annotations

import logging
from typing import List
from fastapi import APIRouter, HTTPException, status, Depends

from db import (
    list_users,
    get_user_by_id,
    update_user,
    delete_user,
    get_user_grading_history,
)
from backend.schemas import (
    UserInfo,
    UsersResponse,
    MessageResponse,
    GradingHistoryInfo,
    GradingHistoryResponse,
    BaseResponse,
    ErrorResponse,
    create_data_response,
    create_error_response_pydantic,
    create_list_response
)
from backend.error_codes import ErrorCodes, ErrorMessages
from backend.deps import require_authenticated_user, require_admin_user
from schemas import User

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/users",
    tags=["用户管理"],
)


@router.get("", response_model=BaseResponse, summary="获取用户列表")
async def get_users(
    active_only: bool = True,
    current_user: User = Depends(require_admin_user),
):
    """
    获取用户列表
    
    需要管理员权限
    """
    logger.info(f"管理员 {current_user.username} 获取用户列表")
    
    users = list_users(active_only=active_only)
    
    user_infos = []
    for user in users:
        user_infos.append(UserInfo(
            id=user.id,
            username=user.username,
            full_name=user.full_name,
            role=user.role,
            is_active=user.is_active,
            created_at=user.created_at.isoformat() if user.created_at else None,
        ))
    
    users_response = UsersResponse(users=user_infos)
    return create_data_response(users_response)


@router.get("/{user_id}", response_model=BaseResponse, summary="获取用户详情")
async def get_user(
    user_id: int,
    current_user: User = Depends(require_authenticated_user),
):
    """
    获取指定用户详情
    
    普通用户只能查看自己的信息，管理员可以查看所有用户
    """
    logger.debug(f"用户 {current_user.username} 获取用户 {user_id} 的详情")
    
    # 权限检查：普通用户只能查看自己
    if current_user.role != "admin" and current_user.id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权查看其他用户信息",
        )
    
    user = get_user_by_id(user_id)
    if not user:
        logger.error(f"用户不存在: user_id={user_id}")
        return create_error_response_pydantic(ErrorCodes.USER_NOT_FOUND)
    
    user_info = UserInfo(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at.isoformat() if user.created_at else None,
    )
    return create_data_response(user_info)


@router.put("/{user_id}", response_model=BaseResponse, summary="更新用户信息")
async def update_user_info(
    user_id: int,
    full_name: str = None,
    role: str = None,
    is_active: bool = None,
    current_user: User = Depends(require_authenticated_user),
):
    """
    更新用户信息
    
    普通用户只能更新自己的基本信息（姓名）
    管理员可以更新所有字段
    """
    logger.info(f"用户 {current_user.username} 更新用户 {user_id} 的信息")
    
    # 权限检查
    if current_user.role != "admin" and current_user.id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权修改其他用户信息",
        )
    
    # 非管理员用户不能修改角色和状态
    if current_user.role != "admin":
        if role is not None or is_active is not None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="无权修改用户角色或状态",
            )
    
    # 构建更新参数
    update_params = {}
    if full_name is not None:
        update_params["full_name"] = full_name
    if role is not None and current_user.role == "admin":
        update_params["role"] = role
    if is_active is not None and current_user.role == "admin":
        update_params["is_active"] = is_active
    
    if not update_params:
        logger.error(f"没有提供要更新的字段: user_id={user_id}")
        return create_error_response_pydantic(ErrorCodes.VALIDATION_MISSING_FIELD, "没有提供要更新的字段")
    
    # 执行更新
    success = update_user(user_id, **update_params)
    if not success:
        logger.error(f"用户更新失败: user_id={user_id}")
        return create_error_response_pydantic(ErrorCodes.USER_UPDATE_FAILED)
    
    # 返回更新后的用户信息
    updated_user = get_user_by_id(user_id)
    if not updated_user:
        logger.error(f"用户不存在: user_id={user_id}")
        return create_error_response_pydantic(ErrorCodes.USER_NOT_FOUND)
    
    updated_user_info = UserInfo(
        id=updated_user.id,
        username=updated_user.username,
        full_name=updated_user.full_name,
        role=updated_user.role,
        is_active=updated_user.is_active,
        created_at=updated_user.created_at.isoformat() if updated_user.created_at else None,
    )
    return create_data_response(updated_user_info)


@router.delete("/{user_id}", response_model=BaseResponse, summary="删除用户")
async def delete_user_account(
    user_id: int,
    current_user: User = Depends(require_admin_user),
):
    """
    删除用户（软删除）
    
    需要管理员权限，将用户设置为非活跃状态
    """
    logger.info(f"管理员 {current_user.username} 删除用户 {user_id}")
    
    # 不能删除自己
    if current_user.id == user_id:
        logger.error(f"尝试删除自己的账号: user_id={user_id}, current_user_id={current_user.id}")
        return create_error_response_pydantic(ErrorCodes.VALIDATION_FAILED, "不能删除自己的账号")
    
    success = delete_user(user_id)
    if not success:
        logger.error(f"用户不存在或删除失败: user_id={user_id}")
        return create_error_response_pydantic(ErrorCodes.USER_DELETE_FAILED)
    
    message_response = MessageResponse(message="用户删除成功")
    return create_data_response(message_response)


@router.get("/{user_id}/grading-history", response_model=BaseResponse, summary="获取用户阅卷历史")
async def get_user_grading_history_api(
    user_id: int,
    limit: int = 50,
    current_user: User = Depends(require_authenticated_user),
):
    """
    获取指定用户的阅卷历史
    
    普通用户只能查看自己的历史，管理员可以查看所有用户
    """
    logger.debug(f"用户 {current_user.username} 获取用户 {user_id} 的阅卷历史")
    
    # 权限检查
    if current_user.role != "admin" and current_user.id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权查看其他用户的阅卷历史",
        )
    
    history = get_user_grading_history(user_id, limit=limit)
    
    history_infos = []
    for h in history:
        history_infos.append(GradingHistoryInfo(
            id=h.id,
            exam_id=h.exam_id,
            student_id=h.student_id,
            question_id=h.question_id,
            user_id=h.user_id,
            operation_type=h.operation_type,
            old_value=h.old_value,
            new_value=h.new_value,
            old_score=h.old_score,
            new_score=h.new_score,
            operation_timestamp=h.operation_timestamp.isoformat() if h.operation_timestamp else "",
        ))
    
    return create_list_response(history_infos, "history") 