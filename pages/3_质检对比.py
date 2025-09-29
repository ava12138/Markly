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
from services.exam_service import ExamService
from ui.comparison_components import ComparisonUIComponents as ComparisonUI
from ui.dashboard_components import DashboardUIComponents as DashboardUI
from ui.auth_components import AuthUIComponents as AuthUI
from ui.base_components import BaseUIComponents
from ui.global_components import GlobalUIComponents

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 页面配置
st.set_page_config(
    page_title="智慧阅卷系统 - 质检对比", 
    layout="wide",
    page_icon="🔍",
    initial_sidebar_state="expanded"
)

# 添加CSS样式
st.html("""
<style>
/* 隐藏主页面的标题 */
.main h1:first-child {
    display: none !important;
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
""")

# 初始化基础会话状态（仅包含必要的配置）
SessionManager.initialize_base_session_state(project_root)

# 样式与环境检查
BaseUIComponents._apply_custom_css()
missing_vars = st.session_state.config_manager.get_missing_vars()
BaseUIComponents.display_env_config_warning(missing_vars)

def display_comparison_header():
    """显示质检对比页面头部"""
    st.html("""
    <div class="comparison-header">
        <h1>🔍 智慧阅卷系统 - 质检对比</h1>
        <p>阅卷情况统计与人工阅卷对比分析</p>
    </div>
    """)

def display_main_content():
    """显示主要内容"""
    # 质检对比头部
    display_comparison_header()
    
    # 显示统一的用户信息栏
    AuthUI.show_unified_user_info_bar()
    
    # 主动获取试卷列表
    if 'all_exams_list' not in st.session_state or not st.session_state['all_exams_list']:
        try:
            st.session_state['all_exams_list'] = ExamService.list_exams()
        except Exception as e:
            logger.error(f"获取试卷列表失败: {e}")
            st.session_state['all_exams_list'] = []
            st.error("获取试卷列表失败，请检查后端服务是否正常。")

    exams_list = st.session_state.get('all_exams_list', [])
    
    selected_exam_id = GlobalUIComponents.create_global_exam_selector(
        exams=exams_list,
        label="选择要分析的试卷",
        key="comparison_global_exam_selector"
    )
    
    if not selected_exam_id:
        st.warning("没有可用的试卷进行分析，请先在“试卷录入”页面上传。")
        return
    
    # 创建两个tab：质检对比和阅卷情况
    tab1, tab2 = st.tabs(["🔍 质检对比", "📊 阅卷情况"])

    with tab1:
        # 质检对比界面
        ComparisonUI.show_quality_comparison(selected_exam_id)

    with tab2:
        st.markdown("## 阅卷情况统计")
        # 阅卷情况界面
        DashboardUI.show_grading_status(selected_exam_id)
    


def display_sidebar():
    """显示侧边栏内容"""
    ComparisonUI.show_comparison_sidebar()

def main():
    """主函数"""
    try:
        # 首先显示主要内容，以确保 session state 被正确初始化
        display_main_content()
        
        # 然后显示侧边栏，它可能依赖于 main content 设置的状态
        display_sidebar()
        
    except Exception as e:
        logger.error(f"质检对比页面显示错误: {e}", exc_info=True)
        st.error(f"页面加载失败: {str(e)}")
        st.info("请尝试刷新页面或联系系统管理员")

if __name__ == "__main__":
    main()