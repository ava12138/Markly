"""backend.routers.auth
用户认证相关路由：登录、注册、登出等
"""
from __future__ import annotations

import logging
from fastapi import APIRouter, HTTPException, status, Depends, Header

from core.db import (
    authenticate_user,
    create_session,
    delete_session,
    create_user,
    cleanup_expired_sessions,
)
from schemas import UserCreate
from backend.schemas import (
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    UserInfo,
    MessageResponse,
)
from backend.deps import get_current_user, require_authenticated_user
from schemas import User

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Authentication"])


@router.post("/login", response_model=LoginResponse, summary="用户登录")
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
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
        )
    
    # 创建会话（延长过期时间到7天）
    session = create_session(user.id, expires_hours=24) 
    if not session:
        logger.error(f"创建会话失败: 用户ID {user.id}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="登录失败，请稍后重试",
        )
    
    logger.info(f"用户登录成功: {request.username}")
    
    return LoginResponse(
        access_token=session.session_token,
        token_type="bearer",
        user=UserInfo(
            id=user.id,
            username=user.username,
            full_name=user.full_name,
            role=user.role,
            is_active=user.is_active,
            created_at=user.created_at.isoformat() if user.created_at else None,
        ),
    )


@router.post("/register", response_model=UserInfo, summary="用户注册")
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
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="用户名已存在或注册失败",
        )
    
    logger.info(f"用户注册成功: {request.username}")
    
    return UserInfo(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
    )


@router.post("/logout", response_model=MessageResponse, summary="用户登出")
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
    
    return MessageResponse(message="登出成功")


@router.get("/me", response_model=UserInfo, summary="获取当前用户信息")
async def get_current_user_info(current_user: User = Depends(require_authenticated_user)):
    """
    获取当前用户信息
    
    返回已认证用户的基本信息
    """
    logger.debug(f"获取用户信息: {current_user.username}")
    
    return UserInfo(
        id=current_user.id,
        username=current_user.username,
        full_name=current_user.full_name,
        role=current_user.role,
        is_active=current_user.is_active,
    )


@router.get("/check", response_model=UserInfo, summary="检查认证状态")
async def check_authentication(current_user: User = Depends(get_current_user)):
    """
    检查用户认证状态
    
    如果用户已认证返回用户信息，否则返回401错误
    """
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户未认证",
        )
    
    return UserInfo(
        id=current_user.id,
        username=current_user.username,
        full_name=current_user.full_name,
        role=current_user.role,
        is_active=current_user.is_active,
    )


@router.post("/cleanup", response_model=MessageResponse, summary="清理过期会话")
async def cleanup_sessions():
    """
    清理过期会话
    
    管理员功能，清理数据库中的过期会话
    """
    logger.info("开始清理过期会话")
    
    deleted_count = cleanup_expired_sessions()
    
    logger.info(f"清理完成，删除了 {deleted_count} 个过期会话")
    
    return MessageResponse(message=f"清理完成，删除了 {deleted_count} 个过期会话") 