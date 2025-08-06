"""认证相关的UI组件
专门处理用户认证界面和用户信息显示
"""
from __future__ import annotations

import streamlit as st
from typing import Optional, Dict, Any
from services import AuthManager


class AuthUIComponents:
    """认证相关的UI组件类"""
    
    @staticmethod
    def show_user_info_sidebar():
        """在侧边栏显示用户信息"""
        if AuthManager.is_authenticated():
            user = st.session_state.current_user
            
            with st.sidebar:
                st.markdown("---")
                st.markdown("**当前用户**")
                st.write(f"👤 {AuthManager.get_user_display_name()}")
                st.write(f"🏷️ {user.get('role', 'Unknown')}")
                
                if st.button("登出", key="logout_btn"):
                    AuthManager.logout()
    
    @staticmethod
    def show_user_info_topbar():
        """在页面顶部显示用户信息"""
        if AuthManager.is_authenticated():
            user = st.session_state.current_user
            
            col1, col2, col3 = st.columns([6, 2, 1])
            
            with col2:
                st.html(f"""
                <div style="text-align: right; padding: 0.5rem; color: #6b7280; font-size: 0.9rem;">
                        👤 {AuthManager.get_user_display_name()}<br>
                    🏷️ {user.get('role', 'Unknown')}
                </div>
                """)
            
            with col3:
                if st.button("登出", key="logout_topbar"):
                    AuthManager.logout()
    
    @staticmethod
    def show_unified_user_info_bar():
        """显示统一的用户信息栏（带登出按钮）"""
        if AuthManager.is_authenticated():
            user = st.session_state.current_user
            role = user.get('role', 'Unknown')
            
            # 检查是否需要登出
            if st.query_params.get("logout") == "true":
                AuthManager.logout()
                st.rerun()
            
            # 使用st.html创建完整的用户信息栏，包含HTML按钮
            st.html(f"""
            <style>
            .user-info-bar {{
                background: rgba(255,255,255,0.95);
                border-radius: 12px;
                padding: 1rem 2rem;
                box-shadow: 0 4px 15px rgba(0,0,0,0.1);
                backdrop-filter: blur(10px);
                border: 1px solid rgba(59, 130, 246, 0.15);
                margin-bottom: 2rem;
                display: flex;
                justify-content: space-between;
                align-items: center;
                min-height: 60px;
            }}
            
            .user-info-text {{
                color: #6b7280;
                font-size: 1rem;
                font-weight: 500;
                display: flex;
                align-items: center;
            }}
            
            .logout-button {{
                background: linear-gradient(135deg, #ef4444 0%, #dc2626 100%);
                color: white;
                border: none;
                border-radius: 8px;
                padding: 8px 16px;
                font-size: 14px;
                font-weight: 600;
                transition: all 0.3s ease;
                box-shadow: 0 2px 4px rgba(0,0,0,0.1);
                cursor: pointer;
                min-width: 80px;
                height: 40px;
                text-decoration: none;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                line-height: 1;
            }}
            
            .logout-button:hover {{
                transform: translateY(-1px);
                box-shadow: 0 4px 8px rgba(0,0,0,0.15);
                background: linear-gradient(135deg, #dc2626 0%, #b91c1c 100%);
                color: white;
                text-decoration: none;
            }}
            </style>
            
            <div class="user-info-bar">
                <div class="user-info-text">
                    👤 {AuthManager.get_user_display_name()} | 🏷️ {role}
                </div>
                <div>
                    <a href="?logout=true" class="logout-button">登出</a>
                </div>
            </div>
            """)
    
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
        if not AuthManager.is_authenticated():
            if redirect:
                st.error("请先登录")
                st.switch_page("智慧阅卷-登录.py")
                st.stop()
            else:
                st.warning("需要登录才能使用此功能")
                return False
        
        # 检查认证状态是否有效
        if not AuthManager.check_authentication():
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