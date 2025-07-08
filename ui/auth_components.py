"""认证相关的UI组件
专门处理用户认证界面和用户信息显示
"""
from __future__ import annotations

import streamlit as st
from typing import Optional, Dict, Any
from utils.auth_manager import auth_manager


class AuthUIComponents:
    """认证相关的UI组件类"""
    
    @staticmethod
    def show_user_info_sidebar():
        """在侧边栏显示用户信息"""
        if auth_manager.is_authenticated():
            user = st.session_state.current_user
            
            with st.sidebar:
                st.markdown("---")
                st.markdown("**当前用户**")
                st.write(f"👤 {auth_manager.get_user_display_name()}")
                st.write(f"🏷️ {user.get('role', 'Unknown')}")
                
                if st.button("登出", key="logout_btn"):
                    auth_manager.logout()
    
    @staticmethod
    def show_user_info_topbar():
        """在页面顶部显示用户信息"""
        if auth_manager.is_authenticated():
            user = st.session_state.current_user
            
            col1, col2, col3 = st.columns([6, 2, 1])
            
            with col2:
                st.markdown(f"""
                <div style="text-align: right; padding: 0.5rem; color: #6b7280; font-size: 0.9rem;">
                    👤 {auth_manager.get_user_display_name()}<br>
                    🏷️ {user.get('role', 'Unknown')}
                </div>
                """, unsafe_allow_html=True)
            
            with col3:
                if st.button("登出", key="logout_topbar"):
                    auth_manager.logout()
    
    @staticmethod 
    def show_user_info(location: str = "sidebar"):
        """显示用户信息
        
        Args:
            location: 显示位置，"sidebar"（侧边栏）或"topbar"（顶部栏）
        """
        if location == "sidebar":
            AuthUIComponents.show_user_info_sidebar()
        elif location == "topbar":
            AuthUIComponents.show_user_info_topbar()
        else:
            raise ValueError(f"不支持的显示位置: {location}")
    
    @staticmethod
    def require_authentication_with_ui(redirect: bool = True) -> bool:
        """要求用户认证，带有UI提示
        
        Args:
            redirect: 是否重定向到登录页面
            
        Returns:
            是否已通过认证
        """
        if not auth_manager.is_authenticated():
            if redirect:
                st.error("请先登录")
                st.switch_page("智慧阅卷-登录.py")
                st.stop()
            else:
                st.warning("需要登录才能使用此功能")
                return False
        
        # 检查认证状态是否有效
        if not auth_manager.check_authentication():
            if redirect:
                st.error("登录已过期，请重新登录")
                st.switch_page("智慧阅卷-登录.py")
                st.stop()
            else:
                st.warning("登录已过期，请重新登录")
                return False
        
        return True
    
    @staticmethod
    def require_role_with_ui(required_role: str, redirect: bool = True) -> bool:
        """要求特定角色权限，带有UI提示
        
        Args:
            required_role: 需要的角色
            redirect: 是否重定向
            
        Returns:
            是否具有所需权限
        """
        if not AuthUIComponents.require_authentication_with_ui(redirect):
            return False
        
        user_role = st.session_state.current_user.get("role", "")
        if user_role != required_role and user_role != "admin":
            if redirect:
                st.error(f"需要 {required_role} 权限才能访问此页面")
                st.stop()
            else:
                st.warning(f"需要 {required_role} 权限")
                return False
        
        return True 