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
        
        # 保护FASTAPI_BASE环境变量，避免被.env文件覆盖（支持off_run.py的8089端口设置）
        original_fastapi_base = os.getenv("FASTAPI_BASE")
        
        # 重新加载.env文件
        load_dotenv(self.env_file, override=True)
        
        # 如果原来有FASTAPI_BASE且与.env中的不同，恢复原值
        if original_fastapi_base and original_fastapi_base != os.getenv("FASTAPI_BASE"):
            os.environ["FASTAPI_BASE"] = original_fastapi_base
        
        env_values = {
            "DASHSCOPE_API_KEY": os.getenv("DASHSCOPE_API_KEY"),
            "API_URL": os.getenv("API_URL"),
            "FASTAPI_BASE": os.getenv("FASTAPI_BASE"),
            "OCR_MODEL_NAME": os.getenv("OCR_MODEL_NAME"),
            "GRADE_MODEL_NAME": os.getenv("GRADE_MODEL_NAME"),
            "API_TIMEOUT": os.getenv("API_TIMEOUT"),
        }
        
        env_status = {key: bool(value) for key, value in env_values.items()}
        
        # 缓存结果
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

    def get_environment_config(self, force_reload=False):
        """获取环境配置（带缓存）"""
        if hasattr(st, 'session_state'):
            # 在Streamlit环境中使用session_state缓存
            if 'env_config_cache' not in st.session_state or force_reload:
                env_check = self._check_environment_variables()
                st.session_state['env_config_cache'] = env_check
                if force_reload:
                    self.reload_env_file()
            
            return st.session_state['env_config_cache']
        else:
            # 非Streamlit环境直接返回
            return self._check_environment_variables()

    def reload_env_file(self):
        """重新加载.env文件"""
        # 保护FASTAPI_BASE环境变量，避免被.env文件覆盖（支持off_run.py的8089端口设置）
        original_fastapi_base = os.getenv("FASTAPI_BASE")
        
        load_dotenv(override=True)
        
        # 如果原来有FASTAPI_BASE且与.env中的不同，恢复原值
        if original_fastapi_base and original_fastapi_base != os.getenv("FASTAPI_BASE"):
            os.environ["FASTAPI_BASE"] = original_fastapi_base