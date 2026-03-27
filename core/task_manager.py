"""
统一任务管理器（基于Redis + SQLite持久化）
职责：
1. 队列管理（发布/消费）- 基于Redis List
2. 任务状态管理 - 基于Redis Hash + SQLite持久化
3. 进度追踪 - 基于Redis Hash
4. 心跳机制 - Worker定期更新，用于僵尸任务检测
5. 僵尸任务恢复 - Monitor定期检查，重置过期任务

状态流转：
PENDING → DEQUEUED → RUNNING → COMPLETED / FAILED

环境变量：
- REDIS_URL: Redis连接地址，默认 redis://localhost:6379/0
- TASK_STALE_MINUTES: 僵尸任务判定分钟数，默认10分钟
- TASK_CHECK_INTERVAL: 僵尸检测间隔（秒），默认60秒
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv

load_dotenv()

try:
    import redis
except ImportError:
    redis = None

from db import (
    create_task_record,
    update_task_progress as _db_update_progress,
    set_task_failed as _db_set_failed,
    cancel_task_record as _db_cancel,
    get_task_record as _db_get_task,
    update_task_priority as _db_update_priority,
    list_tasks as _db_list_tasks,
    claim_task as _db_claim_task,
    update_heartbeat as _db_update_heartbeat,
    complete_task as _db_complete_task,
    get_stale_tasks as _db_get_stale_tasks,
    reset_task_to_pending as _db_reset_task,
    get_task_payload as _db_get_payload,
)

logger = logging.getLogger(__name__)

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
STALE_MINUTES = int(os.getenv("TASK_STALE_MINUTES", "10"))
CHECK_INTERVAL = int(os.getenv("TASK_CHECK_INTERVAL", "60"))


def _get_redis_client() -> "redis.Redis":
    """获取Redis客户端实例（线程安全单例）"""
    if redis is None:
        raise RuntimeError("未安装redis库，请运行: pip install redis")
    return redis.Redis.from_url(REDIS_URL, decode_responses=True)


class TaskStatus:
    """任务状态常量"""
    PENDING = "pending"
    DEQUEUED = "dequeued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskType:
    """任务类型常量"""
    OCR_BATCH = "ocr_batch"
    GRADE_BATCH = "grade_batch"
    OCR_SINGLE = "ocr_single"
    GRADE_SINGLE = "grade_single"


class RedisTaskManager:
    """
    基于Redis的统一任务管理器。

    职责分离：
    - Redis: 高性能队列 + 实时进度缓存
    - SQLite: 任务持久化 + 历史记录 + 崩溃恢复

    核心流程：
    1. create_task() -> 写入SQLite + Redis队列
    2. dequeue_task() -> 从Redis队列取出 + 更新SQLite状态
    3. Worker处理中 -> 定期 heartbeat() 更新心跳
    4. finish_task() -> 更新SQLite + 清除Redis缓存
    5. check_zombie_tasks() -> 定期检测 + 重置僵尸任务
    """

    _instance: Optional["RedisTaskManager"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "RedisTaskManager":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True

        self._redis: Optional["redis.Redis"] = None
        self._monitor_thread: Optional[threading.Thread] = None
        self._stop_monitor = threading.Event()

        self._key_prefix = "task"
        self._queue_prefix = "queue"

        logger.info(f"RedisTaskManager 初始化完成，REDIS_URL={REDIS_URL}")

    @property
    def redis(self) -> "redis.Redis":
        """懒加载Redis连接"""
        if self._redis is None:
            self._redis = _get_redis_client()
        return self._redis

    def _queue_key(self, task_type: str, priority: int = 2) -> str:
        """生成队列键名"""
        return f"{self._queue_prefix}:{task_type}:{priority}"

    def _status_key(self, task_id: str) -> str:
        """生成任务状态缓存键名"""
        return f"{self._key_prefix}:status:{task_id}"

    def create_task(
        self,
        task_type: str,
        total_items: int = 0,
        user_id: Optional[int] = None,
        exam_id: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
        priority: int = 2,
        callback_url: Optional[str] = None,
    ) -> str:
        """
        创建新任务。

        流程：
        1. 生成task_id
        2. 写入SQLite持久化
        3. 推送到Redis队列

        Args:
            task_type: 任务类型
            total_items: 总项目数
            user_id: 用户ID
            exam_id: 考试ID
            parameters: 任务参数
            priority: 优先级（1高, 2中, 3低）
            callback_url: 回调地址

        Returns:
            任务ID
        """
        task_id = f"{task_type}_{uuid.uuid4().hex[:8]}"

        params = parameters or {}
        params["_created_at"] = time.time()

        create_task_record(
            task_id=task_id,
            task_type=task_type,
            status=TaskStatus.PENDING,
            total_items=total_items,
            user_id=user_id,
            exam_id=exam_id,
            parameters=params,
            priority=priority,
            callback_url=callback_url,
        )

        payload = {
            "task_id": task_id,
            "task_type": task_type,
            "exam_id": exam_id,
            "user_id": user_id,
            "parameters": params,
        }

        queue_key = self._queue_key(task_type, priority)
        self.redis.rpush(queue_key, json.dumps(payload))

        self._cache_status(
            task_id,
            {
                "status": TaskStatus.PENDING,
                "total_items": total_items,
                "completed_items": 0,
                "success_count": 0,
                "failed_count": 0,
            },
        )

        logger.info(
            f"创建任务: {task_id}, 类型={task_type}, 总项目={total_items}, 优先级={priority}"
        )
        return task_id

    def dequeue_task(
        self,
        task_types: Optional[List[str]] = None,
        priorities: Optional[List[int]] = None,
        timeout: int = 2,
        worker_id: Optional[str] = None,
    ) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
        """
        从队列中取出任务（阻塞式）。

        流程：
        1. 从Redis队列弹出任务
        2. 写入SQLite（认领任务 + 设置running状态）
        3. 更新Redis状态缓存

        Args:
            task_types: 任务类型列表
            priorities: 优先级列表
            timeout: 阻塞等待秒数
            worker_id: Worker标识（用于僵尸检测）

        Returns:
            (task_id, payload) 或 (None, None)
        """
        if task_types is None:
            task_types = [TaskType.OCR_BATCH, TaskType.GRADE_BATCH]
        if priorities is None:
            priorities = [1, 2, 3]

        if worker_id is None:
            worker_id = f"worker_{uuid.uuid4().hex[:6]}"

        keys = []
        for p in priorities:
            for t in task_types:
                keys.append(self._queue_key(t, p))

        result = self.redis.blpop(keys, timeout=timeout)
        if not result:
            return None, None

        queue_key, raw = result
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {"raw": raw}

        task_id = payload.get("task_id")
        if not task_id:
            logger.error(f"dequeue_task 失败: payload缺少task_id, raw={raw}")
            return None, None

        success = _db_claim_task(task_id, worker_id)
        if not success:
            logger.warning(f"任务 {task_id} 已被其他Worker认领，跳过")
            return self.dequeue_task(task_types, priorities, timeout, worker_id)

        self._cache_status(
            task_id,
            {
                "status": TaskStatus.RUNNING,
                "worker_id": worker_id,
                "started_at": time.time(),
            },
        )

        logger.info(f"Worker {worker_id} 认领任务 {task_id}")
        return task_id, payload

    def heartbeat(self, task_id: str) -> None:
        """
        Worker定期更新心跳（每5-10秒调用一次）。

        流程：
        1. 更新SQLite heartbeat_at
        2. 更新Redis缓存

        Args:
            task_id: 任务ID
        """
        _db_update_heartbeat(task_id)

        self.redis.hset(self._status_key(task_id), "heartbeat_at", time.time())

    def update_progress(
        self,
        task_id: str,
        completed: int = 1,
        success: int = 0,
        failed: int = 0,
    ) -> None:
        """
        更新任务进度。

        Args:
            task_id: 任务ID
            completed: 本次完成数量
            success: 本次成功数量
            failed: 本次失败数量
        """
        _db_update_progress(task_id, completed=completed, success=success, failed=failed)

        status_key = self._status_key(task_id)
        if self.redis.exists(status_key):
            pipe = self.redis.pipeline()
            pipe.hincrby(status_key, "completed_items", completed)
            pipe.hincrby(status_key, "success_count", success)
            pipe.hincrby(status_key, "failed_count", failed)

            total = int(self.redis.hget(status_key, "total_items") or 0)
            completed_items = int(self.redis.hget(status_key, "completed_items") or 0)
            if total > 0 and completed_items >= total:
                pipe.hset(status_key, "status", TaskStatus.COMPLETED)
                pipe.hset(status_key, "completed_at", time.time())

            pipe.execute()

    def finish_task(
        self,
        task_id: str,
        error_message: Optional[str] = None,
        success: bool = True,
    ) -> None:
        """
        标记任务完成（或失败）。

        流程：
        1. 更新SQLite状态
        2. 清除Redis缓存

        Args:
            task_id: 任务ID
            error_message: 错误信息（如失败）
            success: 是否成功
        """
        if success:
            _db_complete_task(task_id)
        else:
            _db_set_failed(task_id, error_message or "unknown error")

        status_key = self._status_key(task_id)
        self.redis.hset(
            status_key,
            {
                "status": TaskStatus.COMPLETED if success else TaskStatus.FAILED,
                "completed_at": time.time(),
                "error_message": error_message or "",
            },
        )

        self.redis.delete(status_key)

        logger.info(f"任务 {task_id} 已结束: {'成功' if success else '失败'}")

    def get_progress(self, task_id: str) -> Optional[Dict[str, Any]]:
        """
        获取任务进度（优先读Redis缓存， fallback到SQLite）。

        Args:
            task_id: 任务ID

        Returns:
            进度信息dict
        """
        status_key = self._status_key(task_id)
        cached = self.redis.hgetall(status_key)

        if cached:
            result = {
                "task_id": task_id,
                "status": cached.get("status", TaskStatus.RUNNING),
                "total_items": int(cached.get("total_items", 0)),
                "completed_items": int(cached.get("completed_items", 0)),
                "success_count": int(cached.get("success_count", 0)),
                "failed_count": int(cached.get("failed_count", 0)),
                "worker_id": cached.get("worker_id"),
                "error_message": cached.get("error_message"),
            }

            started_at = cached.get("started_at")
            if started_at:
                result["elapsed_time"] = time.time() - float(started_at)

            return result

        db_record = _db_get_task(task_id)
        if not db_record:
            return None

        return {
            "task_id": task_id,
            "status": db_record.get("status", TaskStatus.PENDING),
            "total_items": db_record.get("total_items", 0),
            "completed_items": db_record.get("completed_items", 0),
            "success_count": db_record.get("success_count", 0),
            "failed_count": db_record.get("failed_count", 0),
            "worker_id": db_record.get("worker_id"),
            "error_message": db_record.get("error_message"),
            "exam_id": db_record.get("exam_id"),
            "created_at": str(db_record.get("created_at", "")),
        }

    def cancel_task(self, task_id: str) -> bool:
        """
        取消任务。

        Args:
            task_id: 任务ID

        Returns:
            是否成功
        """
        _db_cancel(task_id)

        status_key = self._status_key(task_id)
        self.redis.hset(status_key, "status", TaskStatus.CANCELLED)
        self.redis.delete(status_key)

        logger.info(f"任务 {task_id} 已取消")
        return True

    def is_cancelled(self, task_id: str) -> bool:
        """检查任务是否已取消"""
        progress = self.get_progress(task_id)
        if not progress:
            return False
        return progress.get("status") == TaskStatus.CANCELLED

    def check_zombie_tasks(self, stale_minutes: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        检测并重置僵尸任务。

        僵尸任务定义：状态为running但超过stale_minutes分钟未更新心跳

        流程：
        1. 从SQLite查询所有僵尸任务
        2. 检查已完成项（results表），判断是否可以恢复
        3. 重置为pending状态
        4. 重新入队

        Args:
            stale_minutes: 超时分钟数

        Returns:
            被重置的任务列表
        """
        if stale_minutes is None:
            stale_minutes = STALE_MINUTES

        stale_tasks = _db_get_stale_tasks(stale_minutes)
        reset_tasks = []

        for task in stale_tasks:
            task_id = task["task_id"]
            task_type = task["task_type"]
            completed_items = task.get("completed_items", 0)

            logger.warning(
                f"检测到僵尸任务: {task_id}, "
                f"类型={task_type}, "
                f"已完成={completed_items}/{task.get('total_items', 0)}, "
                f"原Worker={task.get('worker_id')}, "
                f"心跳停止于={task.get('heartbeat_at')}"
            )

            exam_id = task.get("exam_id")
            payload = _db_get_payload(task_id) or {}

            _db_reset_task(task_id)

            queue_key = self._queue_key(task_type, task.get("priority", 2))
            redis_payload = {
                "task_id": task_id,
                "task_type": task_type,
                "exam_id": exam_id,
                "user_id": task.get("user_id"),
                "parameters": payload,
                "_resumed": True,
                "_previous_completed": completed_items,
            }
            self.redis.rpush(queue_key, json.dumps(redis_payload))

            logger.info(f"僵尸任务 {task_id} 已重置并重新入队")
            reset_tasks.append(task_id)

        return reset_tasks

    def start_monitor(self) -> None:
        """启动后台线程定期检测僵尸任务"""
        if self._monitor_thread and self._monitor_thread.is_alive():
            logger.warning("Monitor线程已在运行中")
            return

        self._stop_monitor.clear()
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            daemon=True,
            name="ZombieTaskMonitor",
        )
        self._monitor_thread.start()
        logger.info(f"僵尸任务监控线程已启动，检测间隔={CHECK_INTERVAL}秒，超时阈值={STALE_MINUTES}分钟")

    def stop_monitor(self) -> None:
        """停止僵尸任务监控线程"""
        if self._monitor_thread:
            self._stop_monitor.set()
            self._monitor_thread.join(timeout=5)
            logger.info("僵尸任务监控线程已停止")

    def _monitor_loop(self) -> None:
        """僵尸任务检测循环（后台线程）"""
        while not self._stop_monitor.is_set():
            try:
                reset_tasks = self.check_zombie_tasks()
                if reset_tasks:
                    logger.info(f"本次检测到 {len(reset_tasks)} 个僵尸任务并已重置")
            except Exception as e:
                logger.error(f"僵尸任务检测失败: {e}", exc_info=True)

            self._stop_monitor.wait(CHECK_INTERVAL)

    def _cache_status(self, task_id: str, data: Dict[str, Any]) -> None:
        """更新Redis缓存"""
        status_key = self._status_key(task_id)
        self.redis.hset(status_key, mapping=data)
        self.redis.expire(status_key, 86400)

    def list_tasks(
        self,
        status: Optional[str] = None,
        task_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """列出任务（从SQLite）"""
        return _db_list_tasks(status, task_type, limit, offset)

    def requeue_pending_tasks(self) -> int:
        """
        将所有pending状态的任务重新入队（用于Worker重启恢复）。

        Returns:
            重新入队的任务数
        """
        pending_tasks = _db_list_tasks(status=TaskStatus.PENDING, limit=1000)
        count = 0

        for task in pending_tasks:
            task_id = task["task_id"]
            task_type = task["task_type"]
            priority = task.get("priority", 2)
            payload = _db_get_payload(task_id) or {}

            queue_key = self._queue_key(task_type, priority)
            redis_payload = {
                "task_id": task_id,
                "task_type": task_type,
                "exam_id": task.get("exam_id"),
                "user_id": task.get("user_id"),
                "parameters": payload,
                "_requeued": True,
            }
            self.redis.rpush(queue_key, json.dumps(redis_payload))
            count += 1

        logger.info(f"已将 {count} 个pending任务重新入队")
        return count


task_manager = RedisTaskManager()

__all__ = [
    "task_manager",
    "RedisTaskManager",
    "TaskStatus",
    "TaskType",
]