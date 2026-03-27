"""
任务管理服务
封装任务相关的API调用，为UI层提供统一的任务管理接口
"""
from __future__ import annotations

import logging
from typing import Dict, Any, Optional, List
from services.api_client import api_client

logger = logging.getLogger(__name__)

class TaskService:
    """任务管理服务"""
    
    @staticmethod
    def create_task(
        task_type: str,
        exam_id: str,
        mode: str,
        user_id: Optional[int] = None,
        parameters: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        创建新任务
        
        Args:
            task_type: 任务类型 (ocr_batch, grade_batch等)
            exam_id: 考试ID
            mode: 处理模式
            user_id: 用户ID
            parameters: 额外参数
            
        Returns:
            任务信息，包含task_id
        """
        try:
            # 根据任务类型调用相应的API
            if task_type == "ocr_batch":
                return api_client.batch_ocr_recognition(
                    exam_id=exam_id,
                    mode=mode,
                    user_id=user_id
                )
            elif task_type == "grade_batch":
                return api_client.batch_grade(
                    exam_id=exam_id,
                    mode=mode,
                    user_id=user_id,
                    use_multi_agent=parameters.get("use_multi_agent", False) if parameters else False,
                    question_id=parameters.get("question_id") if parameters else None
                )
            else:
                raise ValueError(f"不支持的任务类型: {task_type}")
        except Exception as e:
            logger.error(f"创建任务失败: {e}")
            raise
    
    @staticmethod
    def get_task_status(task_id: str) -> Optional[Dict[str, Any]]:
        """
        获取任务状态
        
        Args:
            task_id: 任务ID
            
        Returns:
            任务状态信息
        """
        try:
            return api_client.get_task_status(task_id)
        except Exception as e:
            logger.error(f"获取任务状态失败: {e}")
            return None
    
    @staticmethod
    def get_task_progress(task_id: str) -> Optional[Dict[str, Any]]:
        """
        获取任务进度
        
        Args:
            task_id: 任务ID
            
        Returns:
            任务进度信息
        """
        try:
            return api_client.get_task_progress(task_id)
        except Exception as e:
            logger.error(f"获取任务进度失败: {e}")
            return None
    
    @staticmethod
    def cancel_task(task_id: str, force: bool = False) -> bool:
        """
        取消任务
        
        Args:
            task_id: 任务ID
            force: 是否强制停止正在运行的任务
            
        Returns:
            是否成功取消
        """
        try:
            response = api_client.cancel_task(task_id, force=force)
            return response.get("status") == "cancelled"
        except Exception as e:
            logger.error(f"取消任务失败: {e}")
            return False
    
    @staticmethod
    def delete_task(task_id: str) -> bool:
        """
        删除任务
        
        Args:
            task_id: 任务ID
            
        Returns:
            是否成功删除
        """
        try:
            response = api_client.delete_task(task_id)
            return response.get("status") == "deleted"
        except Exception as e:
            logger.error(f"删除任务失败: {e}")
            return False
    
    @staticmethod
    def pause_task(task_id: str) -> bool:
        """
        暂停任务
        
        Args:
            task_id: 任务ID
            
        Returns:
            是否成功暂停
        """
        try:
            response = api_client.pause_task(task_id)
            return response.get("status") == "paused"
        except Exception as e:
            logger.error(f"暂停任务失败: {e}")
            return False
    
    @staticmethod
    def resume_task(task_id: str) -> bool:
        """
        恢复任务
        
        Args:
            task_id: 任务ID
            
        Returns:
            是否成功恢复
        """
        try:
            response = api_client.resume_task(task_id)
            return response.get("status") == "running"
        except Exception as e:
            logger.error(f"恢复任务失败: {e}")
            return False
    
    @staticmethod
    def list_tasks(
        status: Optional[str] = None,
        task_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        """
        获取任务列表
        
        Args:
            status: 任务状态过滤
            task_type: 任务类型过滤
            limit: 限制数量
            offset: 偏移量
            
        Returns:
            任务列表
        """
        try:
            return api_client.list_tasks(
                status=status,
                task_type=task_type,
                limit=limit,
                offset=offset
            )
        except Exception as e:
            logger.error(f"获取任务列表失败: {e}")
            return {"tasks": [], "total": 0}
    
    @staticmethod
    def get_user_tasks(user_id: int) -> List[Dict[str, Any]]:
        """
        获取用户的任务列表
        
        Args:
            user_id: 用户ID
            
        Returns:
            用户任务列表
        """
        try:
            response = api_client.get_user_tasks(user_id)
            return response.get("tasks", [])
        except Exception as e:
            logger.error(f"获取用户任务失败: {e}")
            return []
    
    @staticmethod
    def get_task_stats() -> Dict[str, Any]:
        """
        获取任务统计信息
        
        Returns:
            任务统计信息
        """
        try:
            return api_client.get_task_stats()
        except Exception as e:
            logger.error(f"获取任务统计失败: {e}")
            return {}
    
    @staticmethod
    def cleanup_completed_tasks() -> bool:
        """
        清理已完成的任务
        
        Returns:
            是否成功清理
        """
        try:
            response = api_client.cleanup_completed_tasks()
            return response.get("message") == "已完成任务清理完成"
        except Exception as e:
            logger.error(f"清理任务失败: {e}")
            return False
    
    @staticmethod
    def cleanup_invalid_tasks(max_pending_time: int = 300) -> Dict[str, Any]:
        """
        清理无效任务（pending状态但长时间未启动的任务）
        
        Args:
            max_pending_time: 最大pending时间（秒），默认5分钟
            
        Returns:
            清理结果
        """
        try:
            response = api_client.cleanup_invalid_tasks(max_pending_time)
            return response
        except Exception as e:
            logger.error(f"清理无效任务失败: {e}")
            return {"cleaned_count": 0, "message": f"清理失败: {e}"}
    
    @staticmethod
    def monitor_task_progress(
        task_id: str,
        callback: Optional[callable] = None,
        interval: int = 2,
        max_attempts: int = 3000
    ) -> Dict[str, Any]:
        """
        监控任务进度
        
        Args:
            task_id: 任务ID
            callback: 回调函数
            interval: 检查间隔（秒）
            max_attempts: 最大尝试次数
            
        Returns:
            最终任务状态
        """
        import time
        
        attempts = 0
        while attempts < max_attempts:
            try:
                progress = TaskService.get_task_progress(task_id)
                if not progress:
                    logger.warning(f"无法获取任务进度: {task_id}")
                    break
                
                status = progress.get("status")
                
                if callback:
                    callback(progress)
                
                if status in ["completed", "failed", "cancelled"]:
                    return progress
                
                time.sleep(interval)
                attempts += 1
                
            except Exception as e:
                logger.error(f"监控任务进度失败: {e}")
                break
        
        return {"status": "timeout", "message": "任务监控超时"}
    
    @staticmethod
    def wait_for_task_completion(
        task_id: str,
        timeout: int = 3600
    ) -> Dict[str, Any]:
        """
        等待任务完成
        
        Args:
            task_id: 任务ID
            timeout: 超时时间（秒）
            
        Returns:
            任务完成状态
        """
        import time
        
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                progress = TaskService.get_task_progress(task_id)
                if not progress:
                    break
                
                status = progress.get("status")
                if status in ["completed", "failed", "cancelled"]:
                    return progress
                
                time.sleep(2)
                
            except Exception as e:
                logger.error(f"等待任务完成失败: {e}")
                break
        
        return {"status": "timeout", "message": "任务等待超时"} 