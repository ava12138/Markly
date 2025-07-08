from __future__ import annotations

"""backend.deps
FastAPI Depends 工具：统一提供数据库会话、用户认证等依赖注入。
"""

from contextlib import contextmanager
from typing import Generator, Optional
from fastapi import Depends, HTTPException, status, Header

from core.db.manager import DatabaseManager
from core.db import DB_PATH, get_user_by_session
from schemas import User


@contextmanager
def _session_scope():
    db = DatabaseManager(DB_PATH)
    try:
        yield db.conn
    finally:
        db.close()


async def get_current_user(authorization: Optional[str] = Header(None)) -> Optional[User]:
    """
    获取当前用户（可选认证）
    
    Args:
        authorization: Authorization header，格式: "Bearer <token>"
        
    Returns:
        当前用户对象，未认证返回None
    """
    if not authorization:
        return None
    
    if not authorization.startswith("Bearer "):
        return None
    
    session_token = authorization[7:]  # 移除 "Bearer " 前缀
    
    try:
        user = get_user_by_session(session_token)
        return user
    except Exception:
        return None


async def require_authenticated_user(current_user: Optional[User] = Depends(get_current_user)) -> User:
    """
    要求用户已认证
    
    Args:
        current_user: 当前用户（来自依赖注入）
        
    Returns:
        已认证的用户对象
        
    Raises:
        HTTPException: 用户未认证时抛出401错误
    """
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未认证用户，请先登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="用户账号已禁用",
        )
    
    return current_user


async def require_admin_user(current_user: User = Depends(require_authenticated_user)) -> User:
    """
    要求管理员权限
    
    Args:
        current_user: 当前已认证用户
        
    Returns:
        管理员用户对象
        
    Raises:
        HTTPException: 非管理员用户时抛出403错误
    """
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="需要管理员权限",
        )
    
    return current_user


def get_db() -> Generator:  # type: ignore[return-value]
    """FastAPI Depends: 提供 SQLite 连接，会在请求结束后自动关闭。"""
    with _session_scope() as conn:
        yield conn 