"""token_storage.py
Token持久化存储管理器
使用文件系统实现跨会话的token存储
"""

import os
import json
import logging
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

class TokenStorage:
    """Token持久化存储管理器"""
    
    def __init__(self, storage_dir: str = None):
        """
        初始化Token存储管理器
        
        Args:
            storage_dir: 存储目录，默认为用户主目录下的.xm_auth
        """
        if storage_dir is None:
            # 使用用户主目录下的隐藏文件夹
            self.storage_dir = Path.home() / ".xm_auth"
        else:
            self.storage_dir = Path(storage_dir)
        
        # 确保存储目录存在
        self.storage_dir.mkdir(exist_ok=True, parents=True)
        
        # token文件路径
        self.token_file = self.storage_dir / "auth_token.json"
        
    def save_token(self, token: str, user_info: Dict[str, Any]) -> bool:
        """
        保存token和用户信息到文件
        
        Args:
            token: 认证token
            user_info: 用户信息
            
        Returns:
            保存成功返回True，失败返回False
        """
        try:
            token_data = {
                "token": token,
                "user_info": user_info,
                "saved_at": datetime.now().isoformat(),
                "expires_at": (datetime.now() + timedelta(days=7)).isoformat()  # 7天过期
            }
            
            with open(self.token_file, 'w', encoding='utf-8') as f:
                json.dump(token_data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"Token已保存到: {self.token_file}")
            return True
            
        except Exception as e:
            logger.error(f"保存token失败: {e}")
            return False
    
    def load_token(self) -> Optional[Dict[str, Any]]:
        """
        从文件加载token和用户信息
        
        Returns:
            包含token和用户信息的字典，失败返回None
        """
        try:
            if not self.token_file.exists():
                logger.debug("Token文件不存在")
                return None
            
            with open(self.token_file, 'r', encoding='utf-8') as f:
                token_data = json.load(f)
            
            # 检查是否过期
            expires_at = datetime.fromisoformat(token_data["expires_at"])
            if datetime.now() > expires_at:
                logger.info("Token已过期，删除文件")
                self.clear_token()
                return None
            
            logger.info("成功加载token")
            return token_data
            
        except Exception as e:
            logger.error(f"加载token失败: {e}")
            return None
    
    def clear_token(self) -> bool:
        """
        清除存储的token
        
        Returns:
            清除成功返回True，失败返回False
        """
        try:
            if self.token_file.exists():
                self.token_file.unlink()
                logger.info("Token文件已删除")
            return True
            
        except Exception as e:
            logger.error(f"删除token文件失败: {e}")
            return False
    
    def is_token_valid(self) -> bool:
        """
        检查token是否有效
        
        Returns:
            token存在且未过期返回True，否则返回False
        """
        token_data = self.load_token()
        return token_data is not None

# 全局实例
token_storage = TokenStorage() 