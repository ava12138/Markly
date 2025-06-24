import streamlit as st
import logging
from pathlib import Path
import time
from dotenv import load_dotenv

# 首先加载环境变量
project_root = Path(__file__).parent
load_dotenv(project_root / ".env")

import sys
sys.path.insert(0, str(project_root))

from utils.config_manager import ConfigManager
from utils.session_manager import SessionManager
from utils.ui_components import UIComponents
from core.batch_processor import BatchProcessor

logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 设置页面配置
icon_path = project_root / "data" / "a3-2jdxhblue.png"
st.set_page_config(page_title="智慧阅卷", layout="wide", page_icon=icon_path)

class GradingApp:
    """智慧阅卷应用主类"""
    
    def __init__(self):
        """初始化应用"""
        self.project_root = project_root
        self.config_manager = ConfigManager(project_root)
        self.batch_processor = BatchProcessor(project_root)
        self.ui_components = UIComponents(project_root)
    
    def run_recognition_with_ui(self, exam_paper, ocr_mode):
        """运行OCR识别并显示进度"""
        st.toast("开始自动识别...")
        overall_progress = st.progress(0, text="正在准备识别...")

        try:
            def progress_callback(percentage, text):
                overall_progress.progress(percentage, text=text)
            
            self.batch_processor.run_auto_recognition(
                exam_paper, ocr_mode, on_progress=progress_callback
            )
            
        except Exception as e:
            logger.error(f"自动化OCR处理失败: {e}", exc_info=True)
            st.error(f"自动化OCR处理过程中发生错误: {e}")
        finally:
            overall_progress.empty()
            st.toast("所有图片识别完成！")
            time.sleep(1)
            st.rerun()
    
    def run_grading_with_ui(self, exam_paper, grader_mode):
        """运行批量阅卷并显示进度"""
        progress_bar = st.progress(0, text="准备开始阅卷...")
        
        def progress_callback(percentage, text):
            progress_bar.progress(percentage, text=text)

        try:
            results = self.batch_processor.run_batch_grading(
                exam_paper, grader_mode, on_progress=progress_callback
            )
            
            progress_bar.progress(1.0, text="阅卷完成！结果已保存。")
            st.success(f"批量阅卷完成！共处理 {len(results)} 道题目")
            
            time.sleep(1)
            # 清空进度条后刷新页面以显示批阅结果
            progress_bar.empty()
            st.rerun()
            
        except Exception as e:
            logger.error(f"批量阅卷失败: {e}", exc_info=True)
            st.error(f"批量阅卷过程中发生错误: {e}")
            progress_bar.empty()
    
    def display_main_page(self):
        """显示主页面"""
        st.markdown("<h1 style='text-align: center;'>成人高考理科智慧阅卷</h1>", unsafe_allow_html=True)
        
        # 检查环境配置
        missing_vars = self.config_manager.get_missing_vars()
        if missing_vars:
            self.ui_components.display_env_config_warning(missing_vars)
        
        # 初始化会话状态 - 使用统一的初始化方法
        SessionManager.initialize_unified_session_state(self.project_root)

        # 创建侧边栏并获取配置
        selected_paper, ocr_mode, grader_mode, start_recognition = self.ui_components.create_sidebar()

        if not selected_paper:
            st.info("请在左侧面板选择一个试卷模板以开始。")
            st.stop()
        
        # 处理开始识别按钮
        if start_recognition:
            self.run_recognition_with_ui(selected_paper, ocr_mode)
        
        # 显示题目UI
        sorted_questions = sorted(selected_paper.questions, key=lambda q: q.id)
        for question in sorted_questions:
            SessionManager.get_question_state(question.id)  # 确保所有问题的状态都被初始化
            self.ui_components.display_question_ui(question)

        # 显示阅卷按钮（如果有识别结果）
        if any(st.session_state.get(f"edited_text_{q.id}") for q in selected_paper.questions):
            if self.ui_components.display_grading_button(selected_paper):
                st.toast("开始阅卷...")
                self.run_grading_with_ui(selected_paper, grader_mode)
                st.toast("阅卷完成！")
    
    def run(self):
        """运行应用"""
        self.display_main_page()

if __name__ == "__main__":
    app = GradingApp()
    app.run() 