import streamlit as st
import logging
from pathlib import Path
import time
from dotenv import load_dotenv

# 首先加载环境变量
project_root = Path(__file__).parent.parent
load_dotenv(project_root / ".env")

import sys
sys.path.insert(0, str(project_root))

from utils.config_manager import ConfigManager
from utils.session_manager import SessionManager
from utils.ui_components import UIComponents

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 设置页面配置
icon_path = project_root / "data" / "a3-2jdxhblue.png" 
st.set_page_config(page_title="试卷与答案录入", layout="wide", page_icon=icon_path)

class PaperInputApp:
    """试卷录入应用主类"""
    
    def __init__(self):
        """初始化应用"""
        self.project_root = project_root
        self.config_manager = ConfigManager(project_root)
        self.ui_components = UIComponents(project_root)  # 使用统一的UIComponents
    
    def display_main_page(self):
        """显示主页面"""
        st.title("试卷与答案录入")
        st.markdown("欢迎！请从左侧面板开始，通过OCR辅助创建一个新的阅卷模板。")
        
        # 检查环境配置
        missing_vars = self.config_manager.get_missing_vars()
        if missing_vars:
            self.ui_components.display_env_config_warning(missing_vars)
        
        # 初始化会话状态 - 使用统一的SessionManager初始化方法
        SessionManager.initialize_unified_session_state(self.project_root)
        
        # 创建侧边栏 - 使用试卷录入专用的侧边栏方法
        ocr_mode = self.ui_components.create_paper_input_sidebar()
        
        # 显示OCR识别结果
        self.ui_components.display_ocr_results()
        
        st.markdown("---")
        
        # 显示题目编辑器
        self.ui_components.display_question_editor()
        
        # 显示保存表单
        self.ui_components.display_save_form()
    
    def run(self):
        """运行应用"""
        self.display_main_page()

if __name__ == "__main__":
    app = PaperInputApp()
    app.run() 