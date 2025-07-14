"""user_repo.py
用户信息相关 CRUD 操作。
"""
from __future__ import annotations
from typing import List, Optional
import logging
import hashlib
import bcrypt
from datetime import datetime

from .manager import DatabaseManager
from . import DB_PATH
from schemas import User, UserCreate

__all__ = [
    "create_user",
    "get_user_by_username",
    "get_user_by_id",
    "list_users",
    "update_user",
    "delete_user",
    "verify_password",
    "hash_password",
]

logger = logging.getLogger(__name__)


# ==================== Backend API 客户端相关 ====================

def get_user_by_username(username: str) -> Optional[User]:
    """根据用户名获取用户"""
    logger.debug(f"查询用户: {username}")
    
    sql = """
    SELECT id, username, full_name, role, is_active, created_at, updated_at
    FROM users WHERE username = ?
    """
    
    db = _get_db()
    try:
        row = db.conn.execute(sql, (username,)).fetchone()
        if row:
            logger.debug(f"找到用户: {username}")
            return User(
                id=row[0],
                username=row[1],
                full_name=row[2],
                role=row[3],
                is_active=bool(row[4]),
                created_at=datetime.fromisoformat(row[5]) if row[5] else None,
                updated_at=datetime.fromisoformat(row[6]) if row[6] else None,
            )
        logger.debug(f"未找到用户: {username}")
        return None
    except Exception as e:
        logger.error(f"查询用户失败: {username}, 错误: {e}", exc_info=True)
        return None
    finally:
        db.close()


def get_user_by_id(user_id: int) -> Optional[User]:
    """根据用户ID获取用户"""
    logger.debug(f"查询用户ID: {user_id}")
    
    sql = """
    SELECT id, username, full_name, role, is_active, created_at, updated_at
    FROM users WHERE id = ?
    """
    
    db = _get_db()
    try:
        row = db.conn.execute(sql, (user_id,)).fetchone()
        if row:
            logger.debug(f"找到用户ID: {user_id}")
            return User(
                id=row[0],
                username=row[1],
                full_name=row[2],
                role=row[3],
                is_active=bool(row[4]),
                created_at=datetime.fromisoformat(row[5]) if row[5] else None,
                updated_at=datetime.fromisoformat(row[6]) if row[6] else None,
            )
        logger.debug(f"未找到用户ID: {user_id}")
        return None
    except Exception as e:
        logger.error(f"查询用户失败: {user_id}, 错误: {e}", exc_info=True)
        return None
    finally:
        db.close()


def list_users(active_only: bool = True) -> List[User]:
    """获取用户列表"""
    logger.debug(f"获取用户列表, 仅活跃用户: {active_only}")
    
    sql = """
    SELECT id, username, full_name, role, is_active, created_at, updated_at
    FROM users
    """
    
    if active_only:
        sql += " WHERE is_active = 1"
    
    sql += " ORDER BY created_at DESC"
    
    db = _get_db()
    try:
        rows = db.conn.execute(sql).fetchall()
        users = []
        for row in rows:
            users.append(User(
                id=row[0],
                username=row[1],
                full_name=row[2],
                role=row[3],
                is_active=bool(row[4]),
                created_at=datetime.fromisoformat(row[5]) if row[5] else None,
                updated_at=datetime.fromisoformat(row[6]) if row[6] else None,
            ))
        
        logger.debug(f"获取到 {len(users)} 个用户")
        return users
    except Exception as e:
        logger.error(f"获取用户列表失败, 错误: {e}", exc_info=True)
        return []
    finally:
        db.close()


def update_user(user_id: int, **kwargs) -> bool:
    """更新用户信息"""
    logger.debug(f"更新用户: {user_id}")
    
    # 构建动态SQL
    fields = []
    values = []
    
    for field, value in kwargs.items():
        if field in ['username', 'full_name', 'role', 'is_active']:
            fields.append(f"{field} = ?")
            values.append(value)
    
    if not fields:
        logger.warning("没有有效的字段需要更新")
        return False
    
    fields.append("updated_at = CURRENT_TIMESTAMP")
    values.append(user_id)
    
    sql = f"UPDATE users SET {', '.join(fields)} WHERE id = ?"
    
    db = _get_db()
    try:
        with db.conn:
            cursor = db.conn.execute(sql, values)
            success = cursor.rowcount > 0
        
        if success:
            logger.info(f"成功更新用户: {user_id}")
        else:
            logger.warning(f"用户不存在: {user_id}")
        
        return success
    except Exception as e:
        logger.error(f"更新用户失败: {user_id}, 错误: {e}", exc_info=True)
        return False
    finally:
        db.close()


def delete_user(user_id: int) -> bool:
    """删除用户（软删除）"""
    logger.debug(f"删除用户: {user_id}")
    return update_user(user_id, is_active=False)


# ==================== Scripts 脚本相关 ====================

def create_user(user_data: UserCreate) -> Optional[User]:
    """
    创建新用户
    
    Args:
        user_data: 用户创建数据模型
        
    Returns:
        创建成功的用户对象，失败返回None
    """
    logger.debug(f"开始创建用户: {user_data.username}")
    
    # 检查用户名是否已存在
    if get_user_by_username(user_data.username):
        logger.warning(f"用户名已存在: {user_data.username}")
        return None
    
    password_hash = hash_password(user_data.password)
    
    sql = """
    INSERT INTO users (username, password_hash, full_name, role, is_active)
    VALUES (?, ?, ?, ?, ?)
    """
    
    db = _get_db()
    try:
        with db.conn:
            cursor = db.conn.execute(
                sql,
                (
                    user_data.username,
                    password_hash,
                    user_data.full_name,
                    user_data.role,
                    True,
                ),
            )
            user_id = cursor.lastrowid
        
        logger.info(f"成功创建用户: {user_data.username} (ID: {user_id})")
        return get_user_by_id(user_id)
    
    except Exception as e:
        logger.error(f"创建用户失败: {user_data.username}, 错误: {e}", exc_info=True)
        return None
    finally:
        db.close()


# ==================== Core层其他操作相关 ====================

def hash_password(password: str) -> str:
    """
    使用bcrypt哈希密码（内部系统，复杂度较低）
    
    Args:
        password: 明文密码
        
    Returns:
        bcrypt哈希后的密码字符串
    """
    # 生成盐值并哈希密码（rounds=4，适合内部系统）
    salt = bcrypt.gensalt(rounds=4)
    password_hash = bcrypt.hashpw(password.encode('utf-8'), salt)
    return password_hash.decode('utf-8')


def verify_password(password: str, password_hash: str) -> bool:
    """
    验证密码是否正确
    
    Args:
        password: 用户输入的明文密码
        password_hash: 存储在数据库中的哈希密码
        
    Returns:
        密码正确返回True，否则返回False
    """
    try:
        # 对于新的bcrypt哈希
        if password_hash.startswith('$2b$'):
            return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))
        
        # 向后兼容：对于旧的SHA256哈希（逐步迁移）
        logger.warning("检测到旧的SHA256密码哈希，建议用户重新设置密码")
        return hashlib.sha256(password.encode('utf-8')).hexdigest() == password_hash
        
    except Exception as e:
        logger.error(f"密码验证失败: {e}")
        return False


# ==================== 内部辅助函数 ====================

def _get_db() -> DatabaseManager:
    return DatabaseManager(DB_PATH)


def get_user_password_hash(username: str) -> Optional[str]:
    """
    获取用户密码哈希（仅用于认证）
    
    Args:
        username: 用户名
        
    Returns:
        密码哈希字符串，用户不存在返回None
    """
    logger.debug(f"获取用户密码哈希: {username}")
    
    sql = "SELECT password_hash FROM users WHERE username = ? AND is_active = 1"
    
    db = _get_db()
    try:
        row = db.conn.execute(sql, (username,)).fetchone()
        return row[0] if row else None
    except Exception as e:
        logger.error(f"获取用户密码哈希失败: {username}, 错误: {e}", exc_info=True)
        return None
    finally:
        db.close() 