"""智慧阅卷系统主页
系统的主入口页面，包含登录功能和主要导航
"""
import streamlit as st
import atexit
from services.auth_service import auth_manager
from services.session_service import SessionManager
from pathlib import Path
from ui.auth_components import AuthUIComponents as AuthUI



def _validate_password_strength(password: str) -> bool:
    """
    验证密码强度（内部系统，要求较低）
    
    要求：
    - 至少4个字符即可
    """
    return len(password) >= 4

# 页面配置
st.set_page_config(
    page_title="智慧阅卷系统",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# 统一初始化会话状态（含 ConfigManager）
project_root = Path(__file__).parent
SessionManager.initialize_base_session_state(project_root)

# 主页CSS样式
st.html("""
<style>
/* 隐藏默认的页面标题和侧边栏 */
.main h1:first-child {
    display: none !important;
}

/* 美化顶栏 - 与背景更协调 */
[data-testid="stHeader"] {
    background: rgba(241, 245, 249, 0.85) !important;
    backdrop-filter: blur(10px);
    border-bottom: 1px solid rgba(59, 130, 246, 0.08);
    box-shadow: 0 1px 3px rgba(0,0,0,0.02);
}

/* 美化工具栏 */
[data-testid="stToolbar"] {
    background: rgba(241, 245, 249, 0.85) !important;
    backdrop-filter: blur(10px);
    border-radius: 8px;
    border: 1px solid rgba(59, 130, 246, 0.08);
}

/* 美化菜单按钮 */
[data-testid="stToolbar"] button {
    background: rgba(59, 130, 246, 0.08) !important;
    border: 1px solid rgba(59, 130, 246, 0.15) !important;
    color: #334155 !important;
    border-radius: 6px !important;
    transition: all 0.2s ease !important;
}

[data-testid="stToolbar"] button:hover {
    background: rgba(59, 130, 246, 0.12) !important;
    border-color: rgba(59, 130, 246, 0.25) !important;
}

/* 隐藏侧边栏 */
section[data-testid="stSidebar"] {
    display: none !important;
}

/* 页面背景 - 素雅的蓝色渐变 */
[data-testid="stAppViewContainer"] {
    background: linear-gradient(135deg, #f8fafc 0%, #e2e8f0 50%, #cbd5e1 100%);
    background-attachment: fixed;
}

/* 隐藏默认的页面标题和侧边栏 */
.main h1:first-child {
    display: none !important;
}

/* 主页标题样式 */
.main-title {
    text-align: center;
    color: #1e293b !important;
    font-size: 4.5rem;
    font-weight: 700;
    margin-bottom: 1rem;
    margin-top: 2rem;
    text-shadow: 0 1px 2px rgba(0,0,0,0.1);
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
    text-rendering: optimizeLegibility;
}

.main-subtitle {
    text-align: center;
    color: #475569 !important;
    font-size: 1.8rem;
    margin-bottom: 2rem;
    text-shadow: 0 1px 2px rgba(0,0,0,0.05);
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
    text-rendering: optimizeLegibility;
}

/* 功能卡片内容样式 */
.feature-card h3 {
    color: #000000 !important;
    font-size: 1.5rem;
    margin-bottom: 0.5rem;
    font-weight: 700;
    text-align: center;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
}

.feature-card p {
    color: #111827 !important;
    font-size: 1rem;
    line-height: 1.6;
    text-align: center;
    font-weight: 500;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
}

/* 登录表单样式 */
.login-container {
    background: rgba(255, 255, 255, 0.95);
    border-radius: 20px;
    padding: 3rem;
    box-shadow: 0 20px 40px rgba(0,0,0,0.1);
    backdrop-filter: blur(10px);
    max-width: 450px;
    margin: 0 auto;
    border: 1px solid rgba(59, 130, 246, 0.15);
}

/* 输入框样式 */
.stTextInput > div > div > input {
    border-radius: 12px !important;
    border: 2px solid #e5e7eb !important;
    padding: 16px 20px !important;
    font-size: 16px !important;
    background: white !important;
    transition: all 0.3s ease !important;
    width: 100% !important;
    box-sizing: border-box !important;
}

.stTextInput > div > div > input:focus {
    border-color: #6366f1 !important;
    box-shadow: 0 0 0 4px rgba(99, 102, 241, 0.1) !important;
    transform: translateY(-1px) !important;
}

/* 按钮样式 - 降低对比度 */
.stButton > button {
    background: linear-gradient(135deg, #6366f1 0%, #4f46e5 100%) !important;
    color: white !important;
    border: none !important;
    border-radius: 16px !important;
    padding: 16px 32px !important;
    font-size: 18px !important;
    font-weight: 600 !important;
    transition: all 0.3s ease !important;
    width: 100% !important;
    margin-top: 1rem !important;
}

.stButton > button:hover {
    background: linear-gradient(135deg, #4f46e5 0%, #4338ca 100%) !important;
    transform: translateY(-2px) !important;
    box-shadow: 0 8px 20px rgba(99, 102, 241, 0.3) !important;
}



/* 选项卡样式 */
.stTabs > div > div > div > div {
    background: transparent !important;
    border-bottom: 2px solid rgba(59, 130, 246, 0.3) !important;
}

.stTabs > div > div > div > div > button {
    background: transparent !important;
    color: #64748b !important;
    border: none !important;
    padding: 16px 32px !important;
    font-size: 18px !important;
    font-weight: 500 !important;
    transition: all 0.3s ease !important;
}

.stTabs > div > div > div > div > button[aria-selected="true"] {
    color: #1e293b !important;
    border-bottom: 3px solid #6366f1 !important;
    font-weight: 600 !important;
}

/* 功能卡片样式 */
.feature-card {
    background: rgba(248, 250, 252, 0.9);
    border-radius: 24px;
    padding: 2.5rem;
    box-shadow: 0 8px 25px rgba(0,0,0,0.06);
    margin: 1.5rem 0;
    transition: all 0.3s ease;
    border: 1px solid rgba(59, 130, 246, 0.12);
    backdrop-filter: blur(10px);
}

.feature-card:hover {
    transform: translateY(-4px) !important;
    box-shadow: 0 15px 35px rgba(59, 130, 246, 0.12) !important;
    border-color: rgba(59, 130, 246, 0.3) !important;
}

/* 用户信息栏样式 */
.user-info-bar {
    background: rgba(248, 250, 252, 0.9);
    border-radius: 12px;
    padding: 1rem 2rem;
    box-shadow: 0 4px 15px rgba(0,0,0,0.06);
    backdrop-filter: blur(10px);
    border: 1px solid rgba(59, 130, 246, 0.12);
}

/* 系统特性样式 */
.features-section {
    background: rgba(255, 255, 255, 0.9);
    border-radius: 20px;
    padding: 2rem;
    margin-top: 2rem;
    backdrop-filter: blur(10px);
    border: 1px solid rgba(59, 130, 246, 0.15);
    box-shadow: 0 8px 25px rgba(0,0,0,0.08);
}

/* 确保文字颜色正确显示 */
.stMarkdown {
    color: inherit !important;
}

/* 表单标签样式 */
.stForm > div > div > label {
    color: #374151 !important;
    font-weight: 500 !important;
}

/* 错误和成功消息样式 */
.stAlert {
    border-radius: 8px !important;
}

/* 字体渲染优化 */
* {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
    text-rendering: optimizeLegibility;
}

/* 确保特定区域的文字颜色正确 */
.feature-card h1, .feature-card h2, .feature-card h3, .feature-card h4, .feature-card h5, .feature-card h6 {
    color: #000000 !important;
    font-weight: 700 !important;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
}

.feature-card p {
    color: #111827 !important;
    font-weight: 500 !important;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
}
</style>
""")
st.html("""
<style>
@media (max-height: 1000px) {
    .main-title { font-size: 3.25rem; margin-top: 1rem; margin-bottom: 0.75rem; }
    .main-subtitle { font-size: 1.3rem; margin-bottom: 1rem; }
    .feature-card { padding: 1.5rem; margin: 1rem 0; }
    .feature-card h3 { font-size: 1.3rem; }
    .feature-card p { font-size: 0.95rem; }
    .login-container { padding: 2rem; }
    .stButton > button { padding: 12px 20px; font-size: 16px; margin-top: 0.5rem; }
    .stTextInput > div > div > input { padding: 12px 16px; font-size: 14px; }
    .features-section { padding: 1rem; }
    div[style*="height: 3rem"] { height: 1rem !important; }
    div[style*="height: 2rem"] { height: 0.5rem !important; }
}
@media (max-height: 800px) {
    .main-title { font-size: 2.5rem; margin-top: 0.5rem; margin-bottom: 0.5rem; }
    .main-subtitle { font-size: 1.1rem; margin-bottom: 0.5rem; }
    .feature-card { padding: 1rem; }
    .feature-card h3 { font-size: 1.1rem; }
    .login-container { padding: 1.25rem; }
    .stButton > button { padding: 10px 16px; font-size: 15px; }
    [data-testid="stHeader"] { height: 0; min-height: 0; background: transparent; border: none; box-shadow: none; }
    [data-testid="stToolbar"] { display: none; }
}
</style>
""")

# 检查用户是否已登录
if auth_manager.is_authenticated():
    # 用户已登录，显示主应用界面
    user = auth_manager.get_current_user()
    
    # 主标题
    st.html('<h1 class="main-title">智慧阅卷系统</h1>')
    st.html('<p class="main-subtitle">基于人工智能大模型的智能阅卷平台</p>')
    
    # 添加一些垂直间距
    st.html('<div style="height: 2rem;"></div>')
    
    # 使用4列布局
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.html("""
        <div class="feature-card">
            <h3>📊 数据面板</h3>
            <p>查看系统概览、管理批量操作</p>
        </div>
        """)
        if st.button("进入数据面板", key="nav_dashboard", use_container_width=True):
            st.switch_page("pages/1_数据面板.py")
    
    with col2:
        st.html("""
        <div class="feature-card">
            <h3>📝 阅卷审核</h3>
            <p>进行试卷识别、评分和审核工作</p>
        </div>
        """)
        if st.button("进入阅卷审核", key="nav_grading", use_container_width=True):
            st.switch_page("pages/2_阅卷审核.py")
    
    with col3:
        st.html("""
        <div class="feature-card">
            <h3>🔍 质检对比</h3>
            <p>对比人工与AI评分结果，分析质量</p>
        </div>
        """)
        if st.button("进入质检对比", key="nav_comparison", use_container_width=True):
            st.switch_page("pages/3_质检对比.py")
    
    with col4:
        st.html("""
        <div class="feature-card">
            <h3>📋 试卷录入</h3>
            <p>录入新的试卷模板和答案</p>
        </div>
        """)
        if st.button("进入试卷录入", key="nav_paper_input", use_container_width=True):
            st.switch_page("pages/4_试卷录入.py")
    
    # 添加一些垂直间距
    st.html('<div style="height: 3rem;"></div>')
    
    # 系统信息
    st.html("""
    <div style="
        text-align: center; 
        padding: 2rem;
        -webkit-font-smoothing: antialiased;
        -moz-osx-font-smoothing: grayscale;
        text-rendering: optimizeLegibility;
    ">
        <h4 style="
            color: #1e293b !important; 
            margin-bottom: 1rem;
            font-weight: 600;
            -webkit-font-smoothing: antialiased;
            -moz-osx-font-smoothing: grayscale;
        ">✨ 系统特性</h4>
        <p style="
            color: #475569 !important;
            font-size: 1.1rem;
            line-height: 1.6;
            -webkit-font-smoothing: antialiased;
            -moz-osx-font-smoothing: grayscale;
        ">📝 OCR识别 • 🤖 智能评分 • 👥 用户管理 • 📊 结果分析</p>
        <p style="
            color: #475569 !important;
            font-size: 1.1rem;
            line-height: 1.6;
            -webkit-font-smoothing: antialiased;
            -moz-osx-font-smoothing: grayscale;
        ">🔄 实时处理 • 📈 数据可视化 • 🔒 安全认证</p>
    </div>
    """)

else:
    # 用户未登录，显示登录界面
    st.html('<h1 class="main-title">智慧阅卷系统</h1>')
    st.html('<p class="main-subtitle">基于人工智能大模型的智能阅卷平台</p>')
    
    # 使用列布局让登录表单居中且宽度合适
    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col2:

        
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
                            st.success("登录成功！")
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
        