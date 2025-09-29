"""
用户管理页面
提供用户增删改查和权限管理功能
"""
import streamlit as st
import pandas as pd
import logging
from pathlib import Path
import sys
from typing import List, Dict, Any
from ui.base_components import BaseUIComponents

# --- 初始化与导入 ---
# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from services import AuthManager, SessionManager, ResultService
from ui.auth_components import AuthUIComponents as AuthUI

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 初始化全局和用户管理专属session_state
project_root = Path(__file__).parent.parent
SessionManager.initialize_base_session_state(project_root)
SessionManager.initialize_user_management_page_state()

st.set_page_config(page_title="用户管理", page_icon="👥", layout="wide")
BaseUIComponents._apply_custom_css()

missing_vars = st.session_state.config_manager.get_missing_vars()
BaseUIComponents.display_env_config_warning(missing_vars)

def get_users() -> List[Dict[str, Any]]:
    """获取并缓存用户列表"""
    # 清空缓存，保证获取最新数据（特别是在刚刚认证后）
    if 'user_list_cache_cleared' not in st.session_state:
        st.session_state.user_list = []
        st.session_state.user_list_cache_cleared = True
    
    if not st.session_state.user_list:  # 如果缓存为空，尝试重新获取
        try:
            # active_only=True 显示活跃用户
            st.session_state.user_list = AuthManager.list_users(active_only=True)
            logger.info(f"成功获取用户列表，共 {len(st.session_state.user_list)} 个用户")
        except Exception as e:
            logger.error(f"获取用户列表失败: {e}", exc_info=True)
            st.error(f"获取用户列表失败: {e}")
            st.session_state.user_list = []
    return st.session_state.user_list

def render_user_list_tab(users: List[Dict[str, Any]]):
    """渲染用户列表和操作的Tab"""
    st.subheader("用户列表")
    
    if not users:
        st.info("暂无用户数据")
        return

    df = pd.DataFrame(users)
    df['created_at'] = pd.to_datetime(df['created_at']).dt.strftime('%Y-%m-%d %H:%M')
    df['is_active'] = df['is_active'].map({True: '✅ 活跃', False: '❌ 停用'})
    
    st.dataframe(
        df[['id', 'username', 'role', 'is_active', 'created_at']],
        column_config={
            'id': '用户ID', 'username': '用户名', 'role': '角色',
            'is_active': '状态', 'created_at': '创建时间'
        },
        use_container_width=True
    )
    
    st.subheader("用户操作")
    col1, col2 = st.columns(2)
    
    with col1:
        render_edit_user_section(users)
    
    with col2:
        render_delete_user_section(users)


def render_edit_user_section(users: List[Dict[str, Any]]):
    """渲染编辑用户部分"""
    st.write("**编辑用户**")
    user_options = {f"{user['username']} (ID: {user['id']})": user['id'] for user in users}
    selected_user_key = st.selectbox("选择要编辑的用户", list(user_options.keys()))
    
    if not selected_user_key:
        return

    selected_user_id = user_options[selected_user_key]
    selected_user = next((u for u in users if u['id'] == selected_user_id), None)
    
    if not selected_user:
        st.error("无法找到所选用户。")
        return
        
    with st.form("edit_user_form"):
        new_role = st.selectbox(
            "角色", ["admin", "teacher", "reviewer"],
            index=["admin", "teacher", "reviewer"].index(selected_user.get('role', 'reviewer'))
        )
        new_is_active = st.checkbox("激活状态", value=selected_user.get('is_active', True))
        
        if st.form_submit_button("更新用户"):
            updates = {"role": new_role, "is_active": new_is_active}
            try:
                AuthManager.update_user(selected_user_id, **updates)
                st.success("用户信息更新成功！")
                del st.session_state.user_list # 清除缓存
                st.rerun()
            except Exception as e:
                st.error(f"更新用户失败: {e}")


def render_delete_user_section(users: List[Dict[str, Any]]):
    """渲染删除用户部分"""
    st.write("**删除用户**")
    user_options = {f"{user['username']} (ID: {user['id']})": user['id'] for user in users}
    delete_user_key = st.selectbox("选择要删除的用户", [""] + list(user_options.keys()), key="delete_user_select")
    
    if not delete_user_key:
        return

    delete_user_id = user_options[delete_user_key]
    if st.button("🗑️ 删除此用户", type="secondary"):
        try:
            AuthManager.delete_user(delete_user_id)
            st.success("用户删除成功！")
            del st.session_state.user_list # 清除缓存
            st.rerun()
        except Exception as e:
            st.error(f"删除用户失败: {e}")


def render_add_user_tab():
    """渲染添加新用户的Tab"""
    st.subheader("添加新用户")
    
    with st.form("add_user_form"):
        col1, col2 = st.columns(2)
        with col1:
            new_username = st.text_input("用户名 *", placeholder="输入用户名")
            new_password = st.text_input("密码 *", type="password", placeholder="输入密码")
        with col2:
            new_role = st.selectbox("角色 *", ["reviewer", "teacher", "admin"])
        
        if st.form_submit_button("创建用户", type="primary"):
            if new_username and new_password:
                try:
                    # 注意：注册API可能不直接支持设置角色，这里简化处理
                    AuthManager.register(new_username, new_password)
                    st.success("用户创建成功！请在用户列表进行角色修改。")
                    del st.session_state.user_list # 清除缓存
                    st.rerun()
                except Exception as e:
                    st.error(f"创建用户失败: {e}")
            else:
                st.error("请填写所有必填字段")


def render_history_tab(users: List[Dict[str, Any]]):
    """渲染用户操作历史的Tab"""
    st.subheader("用户操作历史")
    
    if not users:
        st.info("暂无用户，无法查询历史。")
        return

    user_options = {f"{user['username']} (ID: {user['id']})": user['id'] for user in users}
    selected_key = st.selectbox("选择用户查看历史", ["请选择用户"] + list(user_options.keys()), key="history_user_select")
    
    if not selected_key or selected_key == "请选择用户":
        return

    user_id = user_options[selected_key]
    try:
        history = ResultService.get_user_grading_history(user_id)
        if not history:
            st.info("该用户暂无操作历史。")
            return
            
        df = pd.DataFrame(history)
        df['operation_timestamp'] = pd.to_datetime(df['operation_timestamp']).dt.strftime('%Y-%m-%d %H:%M:%S')
        
        # 优化：批量获取信息
        exam_ids = df['exam_id'].unique()
        student_ids = df['student_id'].unique()
        
        exam_names = {eid: SessionManager.get_exam_name(eid) for eid in exam_ids}
        student_codes = {sid: SessionManager.get_student_code(sid) for sid in student_ids}

        df['exam_name'] = df['exam_id'].map(exam_names)
        df['student_code'] = df['student_id'].map(student_codes)
        
        st.dataframe(df[[
            'operation_timestamp', 'exam_name', 'student_code', 'question_id', 
            'operation_type', 'old_value', 'new_value', 'old_score', 'new_score'
        ]], use_container_width=True)

    except Exception as e:
        st.error(f"获取阅卷历史失败: {e}")


def display_user_management_page():
    """显示用户管理主页面"""
    # 首先确保认证状态已初始化和检查
    AuthManager.require_authentication()
    
    # 然后检查管理员权限
    AuthManager.require_role("admin")
    
    # 显示统一的页面用户信息
    AuthUI.show_unified_user_info_bar()

    # 获取用户列表
    users = get_users()
    
    # 创建标签页
    tab1, tab2, tab3 = st.tabs(["👥 用户列表", "➕ 添加用户", "📊 操作历史"])
    
    with tab1:
        render_user_list_tab(users)
    
    with tab2:
        render_add_user_tab()
    
    with tab3:
        render_history_tab(users)
        
# --- 主程序入口 ---
display_user_management_page() 