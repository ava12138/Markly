"""auth_manager.py
前端认证管理器，处理用户登录状态和会话管理
"""
from __future__ import annotations

import logging
import streamlit as st
from typing import Optional, Dict, Any, List
from datetime import datetime
from services import api_client
from services.token_service import token_storage

logger = logging.getLogger(__name__)

class AuthManager:
    """用户认证管理器"""
    
    @staticmethod
    def _init_session_state():
        """初始化会话状态"""
        if "auth_token" not in st.session_state:
            st.session_state.auth_token = None
        if "current_user" not in st.session_state:
            st.session_state.current_user = None
        if "login_time" not in st.session_state:
            st.session_state.login_time = None

    @staticmethod
    def _get_stored_token() -> Optional[str]:
        """从文件系统获取存储的token"""
        token_data = token_storage.load_token()
        return token_data.get("token") if token_data else None

    @staticmethod
    def _store_token(token: str, user_info: Dict[str, Any] = None):
        """将token存储到文件系统"""
        if token and user_info:
            token_storage.save_token(token, user_info)

    @staticmethod
    def _clear_stored_token():
        """清除存储的token"""
        token_storage.clear_token()

    @staticmethod
    def _try_restore_session() -> bool:
        """尝试从存储的token恢复会话"""
        # 如果当前会话已经有token，不需要恢复
        if st.session_state.auth_token:
            return True
            
        # 尝试从文件系统获取存储的token和用户信息
        token_data = token_storage.load_token()
        if not token_data:
            return False
            
        try:
            # 设置token和用户信息
            st.session_state.auth_token = token_data["token"]
            st.session_state.current_user = token_data["user_info"]
            st.session_state.login_time = datetime.now()
            
            logger.info(f"成功恢复用户会话: {token_data['user_info'].get('username')}")
            return True
            
        except Exception as e:
            logger.warning(f"恢复会话失败: {e}")
            # 清除无效token
            st.session_state.auth_token = None
            st.session_state.current_user = None
            AuthManager._clear_stored_token()
            return False

    @staticmethod
    def is_authenticated() -> bool:
        """检查用户是否已认证"""
        # 确保session_state已初始化
        AuthManager._init_session_state()
        
        # 如果当前会话已经有有效认证，返回True
        if st.session_state.auth_token and st.session_state.current_user:
            return True
            
        # 尝试从存储的token恢复会话
        return AuthManager._try_restore_session()

    @staticmethod
    def get_current_user() -> Optional[Dict[str, Any]]:
        """获取当前用户信息"""
        return st.session_state.current_user

    @staticmethod
    def get_current_user_id() -> Optional[int]:
        """获取当前用户ID"""
        user_info = st.session_state.current_user
        return user_info.get("id") if user_info else None

    @staticmethod
    def get_auth_headers() -> Dict[str, str]:
        """获取认证请求头"""
        if st.session_state.auth_token:
            return {"Authorization": f"Bearer {st.session_state.auth_token}"}
        return {}

    @staticmethod
    def login(username: str, password: str) -> bool:
        """
        用户登录
        
        Args:
            username: 用户名
            password: 密码
            
        Returns:
            登录成功返回True，失败返回False
        """
        logger.info(f"用户尝试登录: {username}")
        
        try:
            # 调用后端登录API
            data = api_client.login(username, password)
            
            # 保存认证信息到会话状态
            st.session_state.auth_token = data["access_token"]
            st.session_state.current_user = data["user"]
            st.session_state.login_time = datetime.now()
            
            # 将token存储到文件系统以实现持久化
            AuthManager._store_token(data["access_token"], data["user"])
            
            logger.info(f"用户登录成功: {username}")
            return True
                
        except Exception as e:
            logger.error(f"登录请求失败: {username}, 错误: {e}", exc_info=True)
            return False

    @staticmethod
    def logout():
        """用户登出"""
        logger.info(f"用户登出: {st.session_state.current_user.get('username') if st.session_state.current_user else 'Unknown'}")
        
        try:
            # 调用后端登出API
            if st.session_state.auth_token:
                api_client.logout()
        except Exception as e:
            logger.warning(f"后端登出失败: {e}")
        
        # 清除会话状态
        st.session_state.auth_token = None
        st.session_state.current_user = None
        st.session_state.login_time = None
        
        # 清除存储的token
        AuthManager._clear_stored_token()
        
        # 重新加载页面
        st.rerun()

    @staticmethod
    def register(username: str, password: str, full_name: str = None) -> bool:
        """
        用户注册
        
        Args:
            username: 用户名
            password: 密码
            full_name: 真实姓名（可选）
            
        Returns:
            注册成功返回True，失败返回False
        """
        logger.info(f"用户尝试注册: {username}")
        
        try:
            # 调用后端注册API
            api_client.register(username, password, full_name)
            
            logger.info(f"用户注册成功: {username}")
            return True
                
        except Exception as e:
            logger.error(f"注册请求失败: {username}, 错误: {e}", exc_info=True)
            return False

    @staticmethod
    def check_authentication() -> bool:
        """
        检查当前认证状态是否有效
        
        Returns:
            认证有效返回True，无效返回False
        """
        # 仅当同时存在 token 与用户信息时，直接认为已认证
        if st.session_state.get("auth_token") and st.session_state.get("current_user"):
            return True
        # 若缺少 token，尝试从本地恢复；仍无则未认证
        if not st.session_state.get("auth_token"):
            if not AuthManager._try_restore_session():
                return False
        
        try:
            # 调用后端检查认证状态
            user_data = api_client.check_auth()
            # 由于 APIClient.get 已自动提取 BaseResponse.data，
            # 未认证时此处可能为 {}。仅当包含关键字段时才认为已认证。
            if isinstance(user_data, dict) and user_data.get("id") is not None:
                st.session_state.current_user = user_data
                return True
            return False
                
        except Exception as e:
            logger.warning(f"检查认证状态失败: {e}")
            # 认证失效，清除会话状态
            AuthManager.logout()
            return False

    @staticmethod
    def require_authentication(redirect: bool = True):
        """
        要求用户认证，未认证时显示登录界面或重定向
        
        Args:
            redirect: 是否重定向到登录页面
        """
        if not AuthManager.is_authenticated():
            if redirect:
                st.error("请先登录")
                st.switch_page("智慧阅卷-登录.py")
                st.stop()
            else:
                return False
        
        # 检查认证状态是否有效
        if not AuthManager.check_authentication():
            if redirect:
                st.error("登录已过期，请重新登录")
                st.switch_page("智慧阅卷-登录.py")
                st.stop()
            else:
                return False
        
        return True

    @staticmethod
    def require_role(required_role: str, redirect: bool = True):
        """
        要求特定角色权限
        
        Args:
            required_role: 需要的角色
            redirect: 是否重定向
        """
        if not AuthManager.require_authentication(redirect):
            return False
        
        user_role = st.session_state.current_user.get("role", "")
        if user_role != required_role and user_role != "admin":
            if redirect:
                st.error(f"需要 {required_role} 权限")
                st.stop()
            else:
                return False
        
        return True

    @staticmethod
    def get_user_display_name() -> str:
        """获取用户显示名称"""
        if not AuthManager.is_authenticated():
            return "未登录"
        
        user = st.session_state.current_user
        full_name = user.get("full_name")
        username = user.get("username", "Unknown")
        
        return full_name if full_name else username

    @staticmethod
    def list_users(active_only: bool = True) -> List[Dict[str, Any]]:
        """获取用户列表"""
        return api_client.list_users(active_only)

    @staticmethod
    def update_user(user_id: int, **updates: Dict[str, Any]) -> bool:
        """更新用户信息"""
        return api_client.update_user(user_id, **updates)
    
    @staticmethod
    def delete_user(user_id: int) -> bool:
        """删除用户"""
        return api_client.delete_user(user_id)
    

# 为了保持向后兼容，保留auth_manager别名
auth_manager = AuthManager 