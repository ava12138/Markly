import streamlit as st
import logging
from pathlib import Path
import sys

from dotenv import load_dotenv

# 首先加载环境变量
project_root = Path(__file__).parent.parent  # 修正为项目根目录
load_dotenv(project_root / ".env")

# 导入认证管理器并检查用户权限
sys.path.insert(0, str(project_root))
from services.auth_service import auth_manager

# 检查用户认证，要求用户必须登录
auth_manager.require_authentication()

# 将项目根目录添加到Python路径
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from services.session_service import SessionManager
from ui.dashboard_components import DashboardUIComponents as DashboardUI
from ui.auth_components import AuthUIComponents as AuthUI
from ui.base_components import BaseUIComponents

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 页面配置
st.set_page_config(
    page_title="智慧阅卷系统 - Dashboard", 
    layout="wide",
    page_icon="📊"
)

# 添加CSS样式
st.html("""
<style>
/* 隐藏主页面的标题 */
.main h1:first-child {
    display: none !important;
}

/* 确保侧边栏可见且布局自适应 */
section[data-testid="stSidebar"] {
    display: block !important;
}

/* 确保主内容区域自适应 */
.main .block-container {
    max-width: none !important;
    padding-left: 1rem !important;
    padding-right: 1rem !important;
}

/* 当侧边栏展开时，主内容区域自动调整 */
[data-testid="stSidebar"][data-collapsed="false"] ~ .main .block-container {
    margin-left: 0 !important;
}

/* Dashboard专用样式 */
.dashboard-header {
    background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
    padding: 1rem;
    border-radius: 0.5rem;
    color: white;
    margin-bottom: 1rem;
}

.metric-card {
    background: white;
    padding: 1rem;
    border-radius: 0.5rem;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    margin-bottom: 1rem;
}

.progress-section {
    background: #f8f9fa;
    padding: 1rem;
    border-radius: 0.5rem;
    margin: 1rem 0;
}
</style>
""")

# 初始化全局会话状态（含 ConfigManager）
SessionManager.initialize_base_session_state(project_root)
SessionManager.initialize_dashboard_page_state()

# 样式与环境检查
BaseUIComponents._apply_custom_css()
missing_vars = st.session_state.config_manager.get_missing_vars()
BaseUIComponents.display_env_config_warning(missing_vars)

def display_dashboard_header():
    """显示Dashboard页面头部"""
    st.html("""
    <div class="dashboard-header">
        <h1>📊 智慧阅卷系统 Dashboard</h1>
        <p>系统概览 | 任务管理</p>
    </div>
    """)

def display_main_content():
    """显示主要内容"""
    # Dashboard 头部
    display_dashboard_header()
    
    # 显示统一的用户信息栏
    AuthUI.show_unified_user_info_bar()
    
    # 主要内容区域
    tab1, tab2 = st.tabs(["📈 系统概览", "🎛️ 任务管理"])
    
    with tab1:
        st.markdown("## 系统概览")
        
        # 系统概览统计
        DashboardUI.show_system_overview()
        
        # 添加间隔
        st.markdown("---")
        
        # 快速统计
        DashboardUI.show_quick_stats()
    
    with tab2:
        st.markdown("## 任务管理")
        
        # 检查用户权限（需要teacher或admin权限才能进行任务管理）
        user = auth_manager.get_current_user()
        user_role = user.get("role", "") if user else ""
        
        if user_role not in ["teacher", "admin"]:
            st.warning("需要教师或管理员权限才能进行任务管理")
            st.stop()
        
        # 任务管理界面
        DashboardUI.show_batch_operations()
      

def main():
    """主函数"""
    try:
        
        # 显示主要内容
        display_main_content()
        
    except Exception as e:
        logger.error(f"Dashboard页面显示错误: {e}", exc_info=True)
        st.error(f"页面加载失败: {str(e)}")
        st.info("请尝试刷新页面或联系系统管理员")

if __name__ == "__main__":
    main() 