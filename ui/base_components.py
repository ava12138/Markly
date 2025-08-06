from __future__ import annotations

"""基础 UI 组件，存放通用配置与公共方法。
此文件仅承担 UIConfig 的数据定义以及 BaseUIComponents 封装，
供各业务页面（智慧阅卷 / 试卷录入等）继承使用。
"""

import logging
from typing import List

import streamlit as st

logger = logging.getLogger(__name__)


class BaseUIComponents:
    """纯 UI 组件基类：负责全局 CSS 注入与公共方法，不直接涉及业务逻辑。"""

    # ------------------------------------------------------------------
    # 公共工具
    # ------------------------------------------------------------------
    @staticmethod
    def _apply_custom_css() -> None:
        """向 Streamlit 注入统一 CSS。"""
        custom_css = """
        <style>
        :root {
            --primary-blue: #0066CC;
            --primary-blue-hover: #0052A3;
            --primary-blue-active: #003E7A;
            --accent-blue: #E6F2FF;
            --text-dark: #1A1A1A;
            --text-medium: #666666;
            --border-light: #E0E0E0;
            --success-green: #00B050;
            --warning-orange: #FF8C00;
        }

        .stButton > button,
        button[kind="primary"],
        button[kind="secondary"],
        .stButton button,
        div[data-testid="stButton"] > button,
        .stFormSubmitButton > button,
        .stForm button[type="submit"] {
            background: linear-gradient(135deg, #0066CC 0%, #0052A3 100%) !important;
            color: white !important;
            border: none !important;
            border-radius: 6px !important;
            font-weight: 500 !important;
            font-size: 14px !important;
            padding: 8px 16px !important;
            transition: all 0.2s ease !important;
            box-shadow: 0 2px 4px rgba(0, 102, 204, 0.2) !important;
        }

        .stButton > button:hover,
        button[kind="primary"]:hover,
        button[kind="secondary"]:hover,
        .stButton button:hover,
        div[data-testid="stButton"] > button:hover,
        .stFormSubmitButton > button:hover,
        .stForm button[type="submit"]:hover {
            background: linear-gradient(135deg, #0052A3 0%, #003E7A 100%) !important;
            transform: translateY(-1px) !important;
            box-shadow: 0 4px 8px rgba(0, 102, 204, 0.3) !important;
        }

        .stButton > button:active,
        .stButton > button:focus,
        button[kind="primary"]:active,
        button[kind="primary"]:focus,
        button[kind="secondary"]:active,
        button[kind="secondary"]:focus,
        .stButton button:active,
        .stButton button:focus,
        div[data-testid="stButton"] > button:active,
        div[data-testid="stButton"] > button:focus,
        .stFormSubmitButton > button:active,
        .stFormSubmitButton > button:focus,
        .stForm button[type="submit"]:active,
        .stForm button[type="submit"]:focus {
            background: #003E7A !important;
            transform: translateY(0) !important;
            box-shadow: 0 0 0 3px rgba(0, 102, 204, 0.3) !important;
        }

        .stButton > button:disabled,
        button[kind="primary"]:disabled,
        button[kind="secondary"]:disabled,
        .stButton button:disabled,
        div[data-testid="stButton"] > button:disabled,
        .stFormSubmitButton > button:disabled,
        .stForm button[type="submit"]:disabled {
            background: #F0F0F0 !important;
            color: #666666 !important;
            cursor: not-allowed !important;
            transform: none !important;
            box-shadow: none !important;
        }

        /* 侧边栏、背景等 */
        .css-1d391kg { background-color: #FAFBFC; }
        .stApp { background-color: #FFFFFF; }
        .stSuccess { background-color: rgba(0, 176, 80, 0.1) !important; border-left: 4px solid #00B050 !important; }
        .stWarning { background-color: rgba(255, 140, 0, 0.1) !important; border-left: 4px solid #FF8C00 !important; }
        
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
        </style>
        """
        st.html(custom_css)

    # ------------------------------------------------------------------
    # 公共展示方法
    # ------------------------------------------------------------------
    @staticmethod
    def display_env_config_warning(missing_vars: List[str]):
        """当缺失环境变量时，给出统一告警与示例"""
        if not missing_vars:
            return

        st.error(f"检测到缺少环境变量配置: {', '.join(missing_vars)}")
        st.info("请检查项目根目录的 `.env` 文件，确保所有必要的 API 密钥和配置都已设置。")

        with st.expander("环境变量配置指南"):
            st.code(
                """
# 在项目根目录的 .env 文件中配置以下变量：
DASHSCOPE_API_KEY="your_api_key_here"
API_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
OCR_MODEL_NAME="nanonets/Nanonets-OCR-s"
GRADE_MODEL_NAME="your_grade_model_name"
""",
                language="bash",
            ) 