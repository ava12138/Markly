"""
任务队列（Redis）
提供发布与消费异步任务的基础接口，支持优先级。

环境变量：
- `REDIS_URL`: 连接地址，例如 `redis://localhost:6379/0`

队列键名格式：`queue:{task_type}:{priority}`，其中 priority 越小优先级越高。
"""
from __future__ import annotations

import os
import json
import logging
from typing import Any, Dict, List, Optional, Tuple

try:
    import redis  # type: ignore
except Exception:
    redis = None  # 允许在没有Redis的环境下导入模块，运行时报错

logger = logging.getLogger(__name__)


def _get_redis_client():
    """
    获取 Redis 客户端实例

    Returns:
        redis.Redis: 客户端实例
    Raises:
        RuntimeError: 当 redis 库未安装时
    """
    if redis is None:
        raise RuntimeError("未安装 redis 依赖，请在 requirements.txt 中添加 redis 并安装")
    url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    return redis.Redis.from_url(url, decode_responses=True)


def enqueue_task(task_type: str, payload: Dict[str, Any], priority: int = 2) -> None:
    """
    入队一个任务。

    Args:
        task_type: 任务类型，例如 `ocr_batch` 或 `grade_batch`
        payload: 任务内容（JSON可序列化）
        priority: 优先级（1高，2中，3低）
    """
    r = _get_redis_client()
    key = f"queue:{task_type}:{priority}"
    r.rpush(key, json.dumps(payload))
    logger.info(f"任务已入队: {task_type} priority={priority} task_id={payload.get('task_id')}")


def dequeue_task(task_types: List[str], priorities: List[int] = [1, 2, 3], timeout: int = 2) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """
    从多个队列按优先级阻塞式取出一个任务。

    Args:
        task_types: 可消费的任务类型列表
        priorities: 优先级列表，顺序决定检查顺序
        timeout: 阻塞等待时间（秒），超时返回 (None, None)

    Returns:
        (queue_key, payload) 如果超时无任务，返回 (None, None)
    """
    r = _get_redis_client()
    keys: List[str] = []
    for p in priorities:
        for t in task_types:
            keys.append(f"queue:{t}:{p}")
    res = r.blpop(keys, timeout=timeout)
    if not res:
        return None, None
    queue_key, raw = res
    try:
        payload = json.loads(raw)
    except Exception:
        payload = {"raw": raw}
    return queue_key, payload