"""auth_repo.py
用户认证和会话管理相关操作。
"""
from __future__ import annotations
from typing import Optional
import logging
import secrets
from datetime import datetime, timedelta

from .manager import DatabaseManager
from . import DB_PATH
from schemas import UserSession, User
from .user_repo import get_user_by_username, get_user_password_hash, verify_password

__all__ = [
    "authenticate_user",
    "create_session",
    "get_session",
    "delete_session",
    "cleanup_expired_sessions",
    "get_user_by_session",
]

logger = logging.getLogger(__name__)


# ==================== Backend API 客户端相关 ====================

def authenticate_user(username: str, password: str) -> Optional[User]:
    """
    验证用户身份
    
    Args:
        username: 用户名
        password: 密码
        
    Returns:
        验证成功返回用户对象，失败返回None
    """
    logger.debug(f"验证用户登录: {username}")
    
    # 获取用户信息
    user = get_user_by_username(username)
    if not user:
        logger.warning(f"用户不存在: {username}")
        return None
    
    if not user.is_active:
        logger.warning(f"用户已禁用: {username}")
        return None
    
    # 验证密码
    password_hash = get_user_password_hash(username)
    if not password_hash or not verify_password(password, password_hash):
        logger.warning(f"密码验证失败: {username}")
        return None
    
    logger.info(f"用户验证成功: {username}")
    return user


def create_session(user_id: int, expires_hours: int = 24) -> Optional[UserSession]:
    """
    创建用户会话
    
    Args:
        user_id: 用户ID
        expires_hours: 会话过期小时数，默认24小时
        
    Returns:
        创建成功的会话对象，失败返回None
    """
    logger.debug(f"创建用户会话: 用户ID {user_id}")
    
    # 生成会话令牌
    session_token = secrets.token_urlsafe(32)
    expires_at = datetime.now() + timedelta(hours=expires_hours)
    
    sql = """
    INSERT INTO user_sessions (user_id, session_token, expires_at)
    VALUES (?, ?, ?)
    """
    
    db = _get_db()
    try:
        with db.conn:
            cursor = db.conn.execute(sql, (user_id, session_token, expires_at))
            session_id = cursor.lastrowid
        
        logger.info(f"成功创建会话: 用户ID {user_id}, 会话ID {session_id}")
        return UserSession(
            id=session_id,
            user_id=user_id,
            session_token=session_token,
            expires_at=expires_at,
            created_at=datetime.now(),
        )
    
    except Exception as e:
        logger.error(f"创建会话失败: 用户ID {user_id}, 错误: {e}", exc_info=True)
        return None
    finally:
        db.close()


def get_session(session_token: str) -> Optional[UserSession]:
    """
    根据会话令牌获取会话信息
    
    Args:
        session_token: 会话令牌
        
    Returns:
        有效的会话对象，无效或过期返回None
    """
    logger.debug(f"查询会话: {session_token[:8]}...")
    
    sql = """
    SELECT id, user_id, session_token, expires_at, created_at
    FROM user_sessions
    WHERE session_token = ? AND expires_at > datetime('now','localtime')
    """
    
    db = _get_db()
    try:
        row = db.conn.execute(sql, (session_token,)).fetchone()
        if row:
            logger.debug(f"找到有效会话: {session_token[:8]}...")
            return UserSession(
                id=row[0],
                user_id=row[1],
                session_token=row[2],
                expires_at=datetime.fromisoformat(row[3]),
                created_at=datetime.fromisoformat(row[4]),
            )
        
        logger.debug(f"未找到有效会话: {session_token[:8]}...")
        return None
    
    except Exception as e:
        logger.error(f"查询会话失败: {session_token[:8]}..., 错误: {e}", exc_info=True)
        return None
    finally:
        db.close()


def delete_session(session_token: str) -> bool:
    """
    删除会话（登出）
    
    Args:
        session_token: 会话令牌
        
    Returns:
        删除成功返回True，失败返回False
    """
    logger.debug(f"删除会话: {session_token[:8]}...")
    
    sql = "DELETE FROM user_sessions WHERE session_token = ?"
    
    db = _get_db()
    try:
        with db.conn:
            cursor = db.conn.execute(sql, (session_token,))
            deleted = cursor.rowcount > 0
        
        if deleted:
            logger.info(f"成功删除会话: {session_token[:8]}...")
        else:
            logger.warning(f"会话不存在: {session_token[:8]}...")
        
        return deleted
    
    except Exception as e:
        logger.error(f"删除会话失败: {session_token[:8]}..., 错误: {e}", exc_info=True)
        return False
    finally:
        db.close()


def get_user_by_session(session_token: str) -> Optional[User]:
    """
    通过会话令牌获取用户信息
    
    Args:
        session_token: 会话令牌
        
    Returns:
        有效会话对应的用户对象，无效会话返回None
    """
    logger.debug(f"通过会话获取用户: {session_token[:8]}...")
    
    session = get_session(session_token)
    if not session:
        return None
    
    from .user_repo import get_user_by_id
    return get_user_by_id(session.user_id)


# ==================== Scripts 脚本相关 ====================

def cleanup_expired_sessions() -> int:
    """
    清理过期会话
    
    Returns:
        清理的会话数量
    """
    logger.debug("清理过期会话")
    
    sql = "DELETE FROM user_sessions WHERE expires_at <= datetime('now','localtime')"
    
    db = _get_db()
    try:
        with db.conn:
            cursor = db.conn.execute(sql)
            deleted_count = cursor.rowcount
        
        logger.info(f"清理了 {deleted_count} 个过期会话")
        return deleted_count
    
    except Exception as e:
        logger.error(f"清理过期会话失败: {e}", exc_info=True)
        return 0
    finally:
        db.close()


# ==================== Utils 工具相关 ====================

def extend_session(session_token: str, expires_hours: int = 24) -> bool:
    """
    延长会话有效期
    
    Args:
        session_token: 会话令牌
        expires_hours: 延长的小时数，默认24小时
        
    Returns:
        延长成功返回True，失败返回False
    """
    logger.debug(f"延长会话有效期: {session_token[:8]}...")
    
    new_expires_at = datetime.now() + timedelta(hours=expires_hours)
    
    sql = """
    UPDATE user_sessions 
    SET expires_at = ? 
    WHERE session_token = ? AND expires_at > CURRENT_TIMESTAMP
    """
    
    db = _get_db()
    try:
        with db.conn:
            cursor = db.conn.execute(sql, (new_expires_at, session_token))
            success = cursor.rowcount > 0
        
        if success:
            logger.info(f"成功延长会话有效期: {session_token[:8]}...")
        else:
            logger.warning(f"会话不存在或已过期: {session_token[:8]}...")
        
        return success
    
    except Exception as e:
        logger.error(f"延长会话有效期失败: {session_token[:8]}..., 错误: {e}", exc_info=True)
        return False
    finally:
        db.close()


# ==================== 内部辅助函数 ====================

def _get_db() -> DatabaseManager:
    return DatabaseManager(DB_PATH) 