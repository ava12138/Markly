"""backend.routers.auth
用户认证相关路由：登录、注册、登出等
"""
from __future__ import annotations

import logging
from fastapi import APIRouter, HTTPException, status, Depends, Header

from db import (
    authenticate_user,
    create_session,
    delete_session,
    create_user,
    cleanup_expired_sessions,
)
from schemas import UserCreate, User
from backend.schemas import (
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    UserInfo,
    MessageResponse,
    BaseResponse,
    ErrorResponse,
    create_data_response
)
from backend.error_codes import ErrorCodes, ErrorMessages
from backend.deps import get_current_user, require_authenticated_user

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/auth",
    tags=["认证"],
)


@router.post("/login", response_model=BaseResponse, summary="用户登录")
async def login(request: LoginRequest):
    """
    用户登录
    
    验证用户凭据并返回访问令牌
    """
    logger.info(f"用户尝试登录: {request.username}")
    
    # 首先清理过期会话
    try:
        deleted_count = cleanup_expired_sessions()
        if deleted_count > 0:
            logger.info(f"清理了 {deleted_count} 个过期会话")
    except Exception as e:
        logger.warning(f"清理过期会话失败: {e}")
    
    # 验证用户身份
    user = authenticate_user(request.username, request.password)
    if not user:
        logger.warning(f"登录失败: {request.username}")
        return BaseResponse(
            data={},
            errCode=ErrorCodes.AUTH_LOGIN_FAILED,
            errMsg=ErrorMessages.get_message(ErrorCodes.AUTH_LOGIN_FAILED)
        )
    
    # 创建会话（有效期3天）
    session = create_session(user.id, expires_hours=24*3)
    if not session:
        logger.error(f"创建会话失败: 用户ID {user.id}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="登录失败，请稍后重试",
        )
    
    logger.info(f"用户登录成功: {request.username}")
    
    # 构造成功响应数据
    login_data = {
        "access_token": session.session_token,
        "token_type": "bearer", 
        "user": {
            "id": user.id,
            "username": user.username,
            "full_name": user.full_name,
            "role": user.role,
            "is_active": user.is_active,
            "created_at": user.created_at.isoformat() if user.created_at else None,
        }
    }
    
    return BaseResponse(
        data=login_data,
        errCode=None,
        errMsg=None
    )


@router.post("/register", response_model=BaseResponse, summary="用户注册")
async def register(request: RegisterRequest):
    """
    用户注册
    
    创建新用户账号
    """
    logger.info(f"新用户注册: {request.username}")
    
    # 创建用户数据
    user_data = UserCreate(
        username=request.username,
        password=request.password,
        full_name=request.full_name,
        role="teacher",  # 默认角色为教师
    )
    
    # 创建用户
    user = create_user(user_data)
    if not user:
        logger.warning(f"用户注册失败: {request.username}")
        return BaseResponse(
            data={},
            errCode=ErrorCodes.AUTH_REGISTER_FAILED,
            errMsg=ErrorMessages.get_message(ErrorCodes.AUTH_REGISTER_FAILED)
        )
    
    logger.info(f"用户注册成功: {request.username}")
    
    # 构造成功响应数据
    user_data = {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }
    
    return BaseResponse(
        data=user_data,
        errCode=None,
        errMsg=None
    )


@router.post("/logout", response_model=BaseResponse, summary="用户登出")
async def logout(
    current_user: User = Depends(require_authenticated_user),
    authorization: str = Header(None),
):
    """
    用户登出
    
    删除当前会话令牌
    """
    logger.info(f"用户登出: {current_user.username}")
    
    # 从Authorization header提取token并删除会话
    if authorization and authorization.startswith("Bearer "):
        session_token = authorization[7:]  # 移除 "Bearer " 前缀
        try:
            # 删除指定的会话token
            success = delete_session(session_token)
            if success:
                logger.info(f"成功删除用户 {current_user.username} 的会话")
            else:
                logger.warning(f"会话令牌未找到或已过期: {current_user.username}")
        except Exception as e:
            logger.error(f"删除会话失败: {e}")
            # 即使删除失败也返回成功，因为客户端会丢弃token
    else:
        logger.warning(f"未提供有效的Authorization header: {current_user.username}")
    
    message_response = MessageResponse(message="登出成功")
    return create_data_response(message_response)


@router.get("/me", response_model=BaseResponse, summary="获取当前用户信息")
async def get_current_user_info(current_user: User = Depends(require_authenticated_user)):
    """
    获取当前用户信息
    
    返回已认证用户的基本信息
    """
    logger.debug(f"获取用户信息: {current_user.username}")
    
    # 构造成功响应数据
    user_data = {
        "id": current_user.id,
        "username": current_user.username,
        "full_name": current_user.full_name,
        "role": current_user.role,
        "is_active": current_user.is_active,
        "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
    }
    
    return BaseResponse(
        data=user_data,
        errCode=None,
        errMsg=None
    )


@router.get("/check", response_model=BaseResponse, summary="检查认证状态")
async def check_authentication(current_user: User = Depends(get_current_user)):
    """
    检查用户认证状态
    
    如果用户已认证返回用户信息，否则返回200+errCode
    """
    if not current_user:
        return BaseResponse(
            data={},
            errCode=ErrorCodes.AUTH_TOKEN_INVALID,
            errMsg=ErrorMessages.get_message(ErrorCodes.AUTH_TOKEN_INVALID)
        )
    
    # 构造成功响应数据
    user_data = {
        "id": current_user.id,
        "username": current_user.username,
        "full_name": current_user.full_name,
        "role": current_user.role,
        "is_active": current_user.is_active,
        "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
    }
    
    return BaseResponse(
        data=user_data,
        errCode=None,
        errMsg=None
    )


@router.post("/cleanup", response_model=BaseResponse, summary="清理过期会话")
async def cleanup_sessions():
    """
    清理过期会话
    
    管理员功能，清理数据库中的过期会话
    """
    logger.info("开始清理过期会话")
    
    deleted_count = cleanup_expired_sessions()
    
    logger.info(f"清理完成，删除了 {deleted_count} 个过期会话")
    
    cleanup_message = MessageResponse(message=f"清理完成，删除了 {deleted_count} 个过期会话")
    return create_data_response(cleanup_message) 