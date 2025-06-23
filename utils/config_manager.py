"""
环境配置管理模块
负责检查和管理系统环境变量配置状态
"""

import os
import logging
from pathlib import Path
from dotenv import load_dotenv
import streamlit as st
import time

logger = logging.getLogger(__name__)

class ConfigManager:
    """环境配置管理类"""
    
    def __init__(self, project_root: Path):
        """
        初始化配置管理器
        
        Args:
            project_root: 项目根目录路径
        """
        self.project_root = project_root
        self.env_file = project_root / ".env"
    
    def _get_env_file_mtime(self) -> float:
        """获取.env文件的修改时间"""
        if self.env_file.exists():
            return self.env_file.stat().st_mtime
        return 0
    
    def _should_reload_env(self, force_reload: bool = False) -> bool:
        """判断是否应该重新加载环境变量"""
        if force_reload:
            return True
        
        # 检查是否有缓存
        cache_data = st.session_state.get('env_config_cache_data')
        if cache_data is None:
            return True
        
        # 检查.env文件是否有变化
        current_mtime = self._get_env_file_mtime()
        cached_mtime = cache_data.get('env_file_mtime', 0)
        
        if current_mtime != cached_mtime:
            logger.info(f".env文件已修改，重新加载配置")
            return True
        
        return False
    
    def check_env_config(self, force_reload: bool = False) -> tuple[dict, dict]:
        """
        检查环境变量配置状态
        
        Args:
            force_reload: 是否强制重新加载环境变量
            
        Returns:
            tuple: (环境变量状态字典, 环境变量值字典)
        """
        # 判断是否需要重新加载
        should_reload = self._should_reload_env(force_reload)
        
        # 如果不需要重新加载且有缓存，直接返回缓存
        if not should_reload:
            cache_data = st.session_state.get('env_config_cache_data')
            if cache_data and 'result' in cache_data:
                return cache_data['result']
        
        # 重新加载.env文件
        load_dotenv(self.env_file, override=True)
        if should_reload:
            logger.info("重新加载了.env文件")
        
        env_values = {
            "DASHSCOPE_API_KEY": os.getenv("DASHSCOPE_API_KEY"),
            "API_URL": os.getenv("API_URL"),
            "OCR_MODEL_NAME": os.getenv("OCR_MODEL_NAME"),
            "GRADE_MODEL_NAME": os.getenv("GRADE_MODEL_NAME")
        }
        
        env_status = {key: bool(value) for key, value in env_values.items()}
        
        # 记录日志
        if should_reload or st.session_state.get('env_config_cache_data') is None:
            logger.info(f"环境变量配置状态: {env_status}")
            logger.info(f"当前环境变量值: {env_values}")
        
        # 缓存结果，包含时间戳和文件修改时间
        result = (env_status, env_values)
        st.session_state.env_config_cache_data = {
            'result': result,
            'cache_time': time.time(),
            'env_file_mtime': self._get_env_file_mtime()
        }
        
        return result
    
    def get_missing_vars(self) -> list[str]:
        """
        获取缺失的环境变量列表
        
        Returns:
            list: 缺失的环境变量名称列表
        """
        env_status, _ = self.check_env_config()
        return [key for key, status in env_status.items() if not status]
    
    def is_config_complete(self) -> bool:
        """
        检查配置是否完整
        
        Returns:
            bool: 所有环境变量是否都已配置
        """
        env_status, _ = self.check_env_config()
        return all(env_status.values()) 