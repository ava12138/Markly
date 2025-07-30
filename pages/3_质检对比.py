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
from utils.auth_manager import auth_manager

# 检查用户认证，要求用户必须登录
auth_manager.require_authentication()

# 将项目根目录添加到Python路径
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from utils.session_manager import SessionManager
from ui.comparison_components import ComparisonUIComponents as ComparisonUI
from ui.auth_components import AuthUIComponents as AuthUI
from ui.base_components import BaseUIComponents

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 页面配置
st.set_page_config(
    page_title="智慧阅卷系统 - 质检对比", 
    layout="wide",
    page_icon="🔍"
)

# 添加CSS样式
st.markdown("""
<style>
/* 隐藏主页面的标题 */
.main h1:first-child {
    display: none !important;
}

/* 确保侧边栏可见 */
section[data-testid="stSidebar"] {
    display: block !important;
}

/* 质检对比专用样式 */
.comparison-header {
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
""", unsafe_allow_html=True)

# 初始化基础会话状态（仅包含必要的配置）
SessionManager.initialize_base_session_state(project_root)

# 样式与环境检查
BaseUIComponents._apply_custom_css()
missing_vars = st.session_state.config_manager.get_missing_vars()
BaseUIComponents.display_env_config_warning(missing_vars)

def display_comparison_header():
    """显示质检对比页面头部"""
    st.markdown("""
    <div class="comparison-header">
        <h1>🔍 智慧阅卷系统 - 质检对比</h1>
        <p>人工阅卷与智慧阅卷分数对比分析</p>
    </div>
    """, unsafe_allow_html=True)

def display_main_content():
    """显示主要内容"""
    # 质检对比头部
    display_comparison_header()
    
    # 显示用户信息
    AuthUI.show_user_info_topbar()
    
    ComparisonUI.show_quality_comparison()

def display_sidebar():
    """显示侧边栏内容"""
    ComparisonUI.show_comparison_sidebar()

def main():
    """主函数"""
    try:
        # 显示侧边栏
        display_sidebar()
        
        # 显示主要内容
        display_main_content()
        
    except Exception as e:
        logger.error(f"质检对比页面显示错误: {e}", exc_info=True)
        st.error(f"页面加载失败: {str(e)}")
        st.info("请尝试刷新页面或联系系统管理员")

if __name__ == "__main__":
    main() 