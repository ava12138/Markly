"""用户登录页面
系统的入口页面，用户需要先登录才能使用其他功能
"""
import streamlit as st
from utils.auth_manager import auth_manager
from utils.session_manager import SessionManager
from pathlib import Path
from ui.auth_components import AuthUIComponents

def _validate_password_strength(password: str) -> bool:
    """
    验证密码强度（内部系统，要求较低）
    
    要求：
    - 至少4个字符即可
    """
    return len(password) >= 4

# 页面配置 - 设置为宽布局以便自定义CSS
st.set_page_config(
    page_title="智慧阅卷系统 - 登录",
    page_icon="🔑",
    layout="centered"
)

# 统一初始化会话状态（含 ConfigManager）
project_root = Path(__file__).parent
SessionManager.initialize_base_session_state(project_root)

# 登录页面专用CSS样式
st.markdown("""
<style>
/* 隐藏侧边栏 */
.css-1d391kg {
    display: none !important;
}
section[data-testid="stSidebar"] {
    display: none !important;
}

/* 隐藏页面切换器 */
div[data-testid="stSidebarNav"] {
    display: none !important;
}

/* 调整主内容区域 */
.main .block-container {
    max-width: 600px !important;
    margin: 0 auto !important;
}

/* 登录标题样式 */
.login-title {
    text-align: center;
    color: #1f2937;
    font-size: 2.5rem;
    font-weight: 700;
    margin-bottom: 0.5rem;
}

.login-subtitle {
    text-align: center;
    color: #6b7280;
    font-size: 1.1rem;
    margin-bottom: 2rem;
}

/* 表单样式优化 */
.stForm {
    background: transparent !important;
    border: none !important;
}

/* 输入框样式 */
.stTextInput > div > div > input {
    border-radius: 8px !important;
    border: 2px solid #e5e7eb !important;
    padding: 12px 16px !important;
    font-size: 16px !important;
    width: 280px !important;
    max-width: 100% !important;
}

.stTextInput > div > div > input:focus {
    border-color: #3b82f6 !important;
    box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.1) !important;
}

/* 按钮样式 */
.stButton > button {
    background: linear-gradient(135deg, #3b82f6 0%, #1d4ed8 100%) !important;
    color: white !important;
    border: none !important;
    border-radius: 8px !important;
    padding: 16px 32px !important;
    font-size: 18px !important;
    font-weight: 600 !important;
    width: 280px !important;
    max-width: 100% !important;
    height: 56px !important;
    transition: all 0.2s ease !important;
    margin: 16px auto !important;
    display: block !important;
}

.stButton > button:hover {
    background: linear-gradient(135deg, #1d4ed8 0%, #1e3a8a 100%) !important;
    transform: translateY(-1px) !important;
    box-shadow: 0 4px 12px rgba(59, 130, 246, 0.4) !important;
}

/* 选项卡样式 */
.stTabs > div > div > div > div {
    background: transparent !important;
    border-bottom: 2px solid #e5e7eb !important;
}

.stTabs > div > div > div > div > button {
    background: transparent !important;
    color: #6b7280 !important;
    border: none !important;
    padding: 12px 24px !important;
    font-size: 16px !important;
    font-weight: 500 !important;
}

.stTabs > div > div > div > div > button[aria-selected="true"] {
    color: #3b82f6 !important;
    border-bottom: 2px solid #3b82f6 !important;
}

/* 错误和成功消息样式 */
.stAlert {
    border-radius: 8px !important;
    border: none !important;
    padding: 16px !important;
    margin: 16px 0 !important;
}
</style>
""", unsafe_allow_html=True)

# 检查用户是否已登录
if auth_manager.is_authenticated():
    # 用户已登录，显示主应用
    user = auth_manager.get_current_user()
    
    # 显示用户信息栏在右上角
    col1, col2, col3 = st.columns([6, 2, 1])
    with col2:
        st.markdown(f"""
        <div style="text-align: right; padding: 1rem; color: #6b7280;">
            👤 {auth_manager.get_user_display_name()}<br>
            🏷️ {user.get('role', 'Unknown')}
        </div>
        """, unsafe_allow_html=True)
    
    with col3:
        if st.button("登出", key="logout_main"):
            auth_manager.logout()
    
    # 导航到主应用 - 默认数据面板页面
    st.switch_page("pages/1_数据面板.py")

else:
    # 用户未登录，显示登录界面
    # 创建登录卡片
    st.markdown('<div class="login-card">', unsafe_allow_html=True)
    
    # 系统logo和标题
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown('<h1 class="login-title">智慧阅卷系统</h1>', unsafe_allow_html=True)
        st.markdown('<p class="login-subtitle">基于AI的智能阅卷平台</p>', unsafe_allow_html=True)
    
    # 创建标签页
    tab1, tab2 = st.tabs(["登录", "注册"])
    
    with tab1:
        # 登录表单
        with st.form("login_form", clear_on_submit=False):
            st.markdown("#### 用户登录")
            
            username = st.text_input(
                "用户名", 
                placeholder="请输入用户名",
                label_visibility="visible"
            )
            password = st.text_input(
                "密码", 
                type="password", 
                placeholder="请输入密码",
                label_visibility="visible"
            )
            
            submit_login = st.form_submit_button("登录")
            
            if submit_login:
                if not username or not password:
                    st.error("请输入用户名和密码")
                else:
                    with st.spinner("正在登录..."):
                        success = auth_manager.login(username, password)
                        
                    if success:
                        st.success("登录成功！正在跳转...")
                        st.rerun()
                    else:
                        st.error("登录失败，请检查用户名和密码")
    
    with tab2:
        # 注册表单
        with st.form("register_form", clear_on_submit=True):
            st.markdown("#### 用户注册")
            
            reg_username = st.text_input(
                "用户名", 
                placeholder="请输入用户名（3-50个字符）", 
                key="reg_username"
            )
            reg_password = st.text_input(
                "密码", 
                type="password", 
                placeholder="请输入密码（至少4个字符）", 
                key="reg_password"
            )
            reg_password_confirm = st.text_input(
                "确认密码", 
                type="password", 
                placeholder="请再次输入密码", 
                key="reg_password_confirm"
            )
            reg_full_name = st.text_input(
                "真实姓名", 
                placeholder="请输入真实姓名（可选）", 
                key="reg_full_name"
            )
            
            submit_register = st.form_submit_button("注册")
            
            if submit_register:
                # 表单验证
                if not reg_username or not reg_password:
                    st.error("请输入用户名和密码")
                elif len(reg_username) < 3 or len(reg_username) > 50:
                    st.error("用户名长度应在3-50个字符之间")
                elif len(reg_password) < 4:
                    st.error("密码长度至少4个字符")
                elif not _validate_password_strength(reg_password):
                    st.error("密码长度不够")
                elif reg_password != reg_password_confirm:
                    st.error("两次输入的密码不一致")
                else:
                    with st.spinner("正在注册..."):
                        success = auth_manager.register(
                            username=reg_username,
                            password=reg_password,
                            full_name=reg_full_name if reg_full_name else None
                        )
                        
                    if success:
                        st.success("注册成功！请在登录标签页中登录")
                    else:
                        st.error("注册失败，用户名可能已存在")
    
    st.markdown('</div>', unsafe_allow_html=True)
    
    # 页面底部信息
    st.markdown("---")
    
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown("""
        <div style="text-align: center; color: #6b7280; padding: 1rem;">
            <h4>✨ 系统特性</h4>
            <p>📝 OCR识别 • 🤖 智能评分 • 👥 用户管理 • 📊 结果分析</p>
        </div>
        """, unsafe_allow_html=True)
        
        with st.expander("🛠️ 技术支持"):
            st.markdown("""
            **遇到登录问题？**
            
            1. 确保后端服务已启动
            2. 检查网络连接状态
            3. 确认用户名和密码正确
            4. 清除浏览器缓存后重试
            
            如需技术支持，请联系系统管理员。
            """) 