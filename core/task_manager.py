"""
统一任务管理器
支持OCR、评分等多种任务类型的进度管理
"""
from __future__ import annotations

import time
import threading
import uuid
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, asdict
from enum import Enum

import logging

logger = logging.getLogger(__name__)

# ==================== 数据模型 ====================

class TaskStatus(Enum):
    """任务状态枚举"""
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

class TaskType(Enum):
    """任务类型枚举"""
    OCR_BATCH = "ocr_batch"
    GRADE_BATCH = "grade_batch"
    OCR_SINGLE = "ocr_single"
    GRADE_SINGLE = "grade_single"

@dataclass
class TaskProgress:
    """任务进度数据类"""
    task_id: str
    task_type: str
    status: TaskStatus
    total_items: int
    completed_items: int
    success_count: int
    failed_count: int
    start_time: float
    end_time: Optional[float] = None
    error_message: Optional[str] = None
    user_id: Optional[int] = None
    exam_id: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    priority: Optional[int] = None
    callback_url: Optional[str] = None
    
    @property
    def percentage(self) -> float:
        """计算完成百分比"""
        if self.total_items == 0:
            return 0.0
        return (self.completed_items / self.total_items) * 100
    
    @property
    def elapsed_time(self) -> float:
        """计算已用时间（秒）"""
        end_time = self.end_time or time.time()
        return end_time - self.start_time
    
    @property
    def estimated_remaining_time(self) -> float:
        """估算剩余时间（秒）"""
        if self.completed_items == 0:
            return 0.0
        elapsed = self.elapsed_time
        rate = self.completed_items / elapsed
        remaining_items = self.total_items - self.completed_items
        return remaining_items / rate if rate > 0 else 0.0

# ==================== 任务管理器 ====================

class TaskManager:
    """统一任务管理器"""
    
    def __init__(self):
        self._lock = threading.Lock()
        self._tasks: Dict[str, TaskProgress] = {}
        self._cleanup_interval = 3600  # 1小时清理一次
        self._last_cleanup = time.time()
        self._max_tasks = 1000  # 最大任务数量限制
    
    def create_task(
        self, 
        task_type: str,
        total_items: int = 0,
        user_id: Optional[int] = None,
        exam_id: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
        priority: int = 2,
        callback_url: Optional[str] = None
    ) -> str:
        """
        创建新任务
        
        Args:
            task_type: 任务类型
            total_items: 总项目数
            user_id: 用户ID
            exam_id: 考试ID
            parameters: 额外参数
            
        Returns:
            任务ID
        """
        # 清理旧任务
        self.cleanup_old_tasks()
        
        # 检查任务数量限制
        if len(self._tasks) >= self._max_tasks:
            # 强制清理一些旧任务
            self._force_cleanup()
        
        task_id = f"{task_type}_{uuid.uuid4().hex[:8]}"
        
        with self._lock:
            self._tasks[task_id] = TaskProgress(
                task_id=task_id,
                task_type=task_type,
                status=TaskStatus.PENDING,
                total_items=total_items,
                completed_items=0,
                success_count=0,
                failed_count=0,
                start_time=time.time(),
                user_id=user_id,
                exam_id=exam_id,
                parameters=parameters,
                priority=priority,
                callback_url=callback_url
            )
        
        logger.info(f"创建任务: {task_id}, 类型: {task_type}, 总项目: {total_items}")
        return task_id
    
    def start_task(self, task_id: str, total_items: Optional[int] = None) -> None:
        """开始任务"""
        with self._lock:
            if task_id in self._tasks:
                task = self._tasks[task_id]
                task.status = TaskStatus.RUNNING
                if total_items is not None:
                    task.total_items = total_items
                logger.info(f"开始任务: {task_id}")
    
    def update_progress(
        self, 
        task_id: str, 
        completed: int = 1, 
        success: int = 0, 
        failed: int = 0
    ) -> None:
        """更新任务进度"""
        with self._lock:
            if task_id in self._tasks:
                task = self._tasks[task_id]
                task.completed_items += completed
                task.success_count += success
                task.failed_count += failed
                
                # 检查是否完成
                if task.completed_items >= task.total_items:
                    task.status = TaskStatus.COMPLETED
                    task.end_time = time.time()
                    logger.debug(f"任务完成: {task_id}, 成功: {task.success_count}, 失败: {task.failed_count}")
    
    def mark_task_failed(self, task_id: str, error_message: str) -> None:
        """标记任务失败"""
        with self._lock:
            if task_id in self._tasks:
                task = self._tasks[task_id]
                task.status = TaskStatus.FAILED
                task.error_message = error_message
                task.end_time = time.time()
                logger.error(f"任务失败: {task_id}, 错误: {error_message}")
    
    def cancel_task(self, task_id: str) -> None:
        """取消任务"""
        with self._lock:
            if task_id in self._tasks:
                task = self._tasks[task_id]
                task.status = TaskStatus.CANCELLED
                task.end_time = time.time()
                logger.info(f"任务取消: {task_id}")
    
    def is_cancelled(self, task_id: str) -> bool:
        """检查任务是否被取消"""
        with self._lock:
            if task_id in self._tasks:
                return self._tasks[task_id].status == TaskStatus.CANCELLED
            return False
    
    def pause_task(self, task_id: str) -> None:
        """暂停任务"""
        with self._lock:
            if task_id in self._tasks:
                task = self._tasks[task_id]
                if task.status == TaskStatus.RUNNING:
                    task.status = TaskStatus.PAUSED
                    logger.info(f"任务暂停: {task_id}")
    
    def resume_task(self, task_id: str) -> None:
        """恢复任务"""
        with self._lock:
            if task_id in self._tasks:
                task = self._tasks[task_id]
                if task.status == TaskStatus.PAUSED:
                    task.status = TaskStatus.RUNNING
                    logger.info(f"任务恢复: {task_id}")
    
    def is_paused(self, task_id: str) -> bool:
        """检查任务是否被暂停"""
        with self._lock:
            if task_id in self._tasks:
                return self._tasks[task_id].status == TaskStatus.PAUSED
            return False
    
    def get_progress(self, task_id: str) -> Optional[Dict[str, Any]]:
        """获取任务进度"""
        with self._lock:
            if task_id not in self._tasks:
                return None
            
            task = self._tasks[task_id]
            result = asdict(task)
            result['status'] = task.status.value
            result['percentage'] = task.percentage
            result['elapsed_time'] = task.elapsed_time
            result['estimated_remaining_time'] = task.estimated_remaining_time
            
            return result
    
    def get_all_tasks(self) -> Dict[str, Dict[str, Any]]:
        """获取所有任务信息"""
        with self._lock:
            result = {}
            for task_id, task in self._tasks.items():
                task_info = asdict(task)
                task_info['status'] = task.status.value
                task_info['percentage'] = task.percentage
                task_info['elapsed_time'] = task.elapsed_time
                task_info['estimated_remaining_time'] = task.estimated_remaining_time
                result[task_id] = task_info
            return result
    
    def get_tasks_by_type(self, task_type: str) -> List[Dict[str, Any]]:
        """根据类型获取任务列表"""
        with self._lock:
            result = []
            for task_id, task in self._tasks.items():
                if task.task_type == task_type:
                    task_info = asdict(task)
                    task_info['status'] = task.status.value
                    task_info['percentage'] = task.percentage
                    task_info['elapsed_time'] = task.elapsed_time
                    task_info['estimated_remaining_time'] = task.estimated_remaining_time
                    result.append(task_info)
            return result
    
    def get_tasks_by_user(self, user_id: int) -> List[Dict[str, Any]]:
        """根据用户ID获取任务列表"""
        with self._lock:
            result = []
            for task_id, task in self._tasks.items():
                if task.user_id == user_id:
                    task_info = asdict(task)
                    task_info['status'] = task.status.value
                    task_info['percentage'] = task.percentage
                    task_info['elapsed_time'] = task.elapsed_time
                    task_info['estimated_remaining_time'] = task.estimated_remaining_time
                    result.append(task_info)
            return result
    
    def cleanup_old_tasks(self) -> None:
        """清理旧任务"""
        current_time = time.time()
        if current_time - self._last_cleanup > self._cleanup_interval:
            with self._lock:
                # 保留最近2小时的任务
                cutoff_time = current_time - 7200
                old_tasks = [
                    task_id for task_id, task in self._tasks.items()
                    if task.end_time and task.end_time < cutoff_time
                ]
                for task_id in old_tasks:
                    del self._tasks[task_id]
                self._last_cleanup = current_time
                if old_tasks:
                    logger.info(f"清理了 {len(old_tasks)} 个旧任务")
    
    def _force_cleanup(self) -> None:
        """强制清理任务"""
        with self._lock:
            # 按完成时间排序，删除最旧的任务
            sorted_tasks = sorted(
                self._tasks.items(),
                key=lambda x: x[1].end_time or x[1].start_time
            )
            
            # 删除前20%的任务
            delete_count = len(sorted_tasks) // 5
            for i in range(delete_count):
                task_id, _ = sorted_tasks[i]
                del self._tasks[task_id]
            
            logger.warning(f"强制清理了 {delete_count} 个任务")
    
    def get_stats(self) -> Dict[str, Any]:
        """获取任务统计信息"""
        with self._lock:
            stats = {
                "total_tasks": len(self._tasks),
                "running_tasks": 0,
                "completed_tasks": 0,
                "failed_tasks": 0,
                "cancelled_tasks": 0,
                "task_types": {},
                "users": {}
            }
            
            for task_id, task in self._tasks.items():
                # 状态统计
                if task.status == TaskStatus.RUNNING:
                    stats['running_tasks'] += 1
                elif task.status == TaskStatus.COMPLETED:
                    stats['completed_tasks'] += 1
                elif task.status == TaskStatus.FAILED:
                    stats['failed_tasks'] += 1
                elif task.status == TaskStatus.CANCELLED:
                    stats['cancelled_tasks'] += 1
                
                # 类型统计
                if task.task_type not in stats['task_types']:
                    stats['task_types'][task.task_type] = 0
                stats['task_types'][task.task_type] += 1
                
                # 用户统计
                if task.user_id:
                    if task.user_id not in stats['users']:
                        stats['users'][task.user_id] = 0
                    stats['users'][task.user_id] += 1
            
            return stats

    def cleanup_invalid_tasks(self, max_pending_time: int = 300) -> int:
        """
        清理无效任务（pending状态但长时间未启动的任务）
        
        Args:
            max_pending_time: 最大pending时间（秒），默认5分钟
            
        Returns:
            清理的任务数量
        """
        current_time = time.time()
        cleaned_count = 0
        
        with self._lock:
            invalid_tasks = []
            for task_id, task in self._tasks.items():
                if (task.status == TaskStatus.PENDING and 
                    current_time - task.start_time > max_pending_time):
                    invalid_tasks.append(task_id)
            
            for task_id in invalid_tasks:
                del self._tasks[task_id]
                cleaned_count += 1
                logger.info(f"清理无效任务: {task_id}")
        
        if cleaned_count > 0:
            logger.info(f"清理了 {cleaned_count} 个无效任务")
        
        return cleaned_count

    def force_stop_task(self, task_id: str) -> bool:
        """
        强制停止任务（用于正在运行的任务）
        
        Args:
            task_id: 任务ID
            
        Returns:
            是否成功停止
        """
        with self._lock:
            if task_id in self._tasks:
                task = self._tasks[task_id]
                if task.status == TaskStatus.RUNNING:
                    task.status = TaskStatus.CANCELLED
                    task.end_time = time.time()
                    logger.info(f"强制停止任务: {task_id}")
                    return True
                else:
                    logger.warning(f"任务 {task_id} 不在运行状态，无法强制停止")
                    return False
            return False
    
    def delete_task(self, task_id: str) -> bool:
        """
        删除任务（从任务管理器中完全移除）
        
        Args:
            task_id: 任务ID
            
        Returns:
            是否成功删除
        """
        with self._lock:
            if task_id in self._tasks:
                del self._tasks[task_id]
                logger.info(f"删除任务: {task_id}")
                return True
            else:
                logger.warning(f"任务 {task_id} 不存在")
                return False

# 全局任务管理器实例
task_manager = TaskManager()