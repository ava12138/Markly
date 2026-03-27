"""
任务持久化仓库
提供创建、更新、查询、取消、优先级调整等操作。
"""
from __future__ import annotations

import json
from typing import Any, Dict, Optional, List
import logging

from .manager import DatabaseManager
from . import DB_PATH

logger = logging.getLogger(__name__)


def _get_db() -> DatabaseManager:
    """
    获取数据库管理实例
    Returns:
        DatabaseManager
    """
    return DatabaseManager(DB_PATH)


def create_task_record(task_id: str, task_type: str, status: str, total_items: int,
                       user_id: Optional[int], exam_id: Optional[str], parameters: Optional[Dict[str, Any]],
                       priority: int = 2, callback_url: Optional[str] = None) -> None:
    """
    创建任务记录

    Args:
        task_id: 任务ID
        task_type: 任务类型
        status: 初始状态
        total_items: 总项目数
        user_id: 用户ID
        exam_id: 考试ID
        parameters: 任务参数
        priority: 优先级（1高,2中,3低）
        callback_url: 回调地址
    """
    db = _get_db()
    try:
        params_json = json.dumps(parameters or {})
        cursor = db.conn.cursor()
        cursor.execute(
            """
            INSERT INTO tasks (task_id, task_type, status, total_items, completed_items, success_count,
                               failed_count, priority, callback_url, user_id, exam_id, parameters)
            VALUES (?, ?, ?, ?, 0, 0, 0, ?, ?, ?, ?, ?)
            """,
            (task_id, task_type, status, total_items, priority, callback_url, user_id, exam_id, params_json)
        )
        db.conn.commit()
        logger.info(f"创建任务记录: {task_id} ({task_type})")
    except Exception as e:
        db.conn.rollback()
        logger.error(f"创建任务记录失败: {e}")
        raise
    finally:
        db.close()


def update_task_progress(task_id: str, status: Optional[str] = None, completed: int = 0,
                         success: int = 0, failed: int = 0) -> None:
    """
    更新任务进度
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        # 读取当前值
        cursor.execute("SELECT completed_items, success_count, failed_count FROM tasks WHERE task_id = ?", (task_id,))
        row = cursor.fetchone()
        if not row:
            logger.warning(f"任务不存在: {task_id}")
            return
        completed_items, success_count, failed_count = row

        completed_items = int(completed_items) + int(completed)
        success_count = int(success_count) + int(success)
        failed_count = int(failed_count) + int(failed)

        if status is None:
            cursor.execute(
                """
                UPDATE tasks
                SET completed_items = ?, success_count = ?, failed_count = ?
                WHERE task_id = ?
                """,
                (completed_items, success_count, failed_count, task_id)
            )
        else:
            cursor.execute(
                """
                UPDATE tasks
                SET status = ?, completed_items = ?, success_count = ?, failed_count = ?
                WHERE task_id = ?
                """,
                (status, completed_items, success_count, failed_count, task_id)
            )
        db.conn.commit()
    except Exception as e:
        db.conn.rollback()
        logger.error(f"更新任务进度失败: {e}")
        raise
    finally:
        db.close()


def set_task_failed(task_id: str, error_message: str) -> None:
    """
    标记任务失败
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute(
            "UPDATE tasks SET status = ?, parameters = ? WHERE task_id = ?",
            ("failed", json.dumps({"error": error_message}), task_id)
        )
        db.conn.commit()
    except Exception as e:
        db.conn.rollback()
        logger.error(f"标记任务失败失败: {e}")
        raise
    finally:
        db.close()


def cancel_task_record(task_id: str) -> None:
    """
    取消任务
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute("UPDATE tasks SET status = ? WHERE task_id = ?", ("cancelled", task_id))
        db.conn.commit()
    except Exception as e:
        db.conn.rollback()
        logger.error(f"取消任务失败: {e}")
        raise
    finally:
        db.close()


def get_task_record(task_id: str) -> Optional[Dict[str, Any]]:
    """
    获取任务记录
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute(
            """
            SELECT task_id, task_type, status, total_items, completed_items, success_count,
                   failed_count, priority, callback_url, user_id, exam_id, parameters,
                   created_at, updated_at
            FROM tasks WHERE task_id = ?
            """,
            (task_id,)
        )
        row = cursor.fetchone()
        if not row:
            return None
        keys = [
            "task_id","task_type","status","total_items","completed_items","success_count",
            "failed_count","priority","callback_url","user_id","exam_id","parameters",
            "created_at","updated_at"
        ]
        data = {k: v for k, v in zip(keys, row)}
        # 解包参数
        try:
            data["parameters"] = json.loads(data.get("parameters") or "{}")
        except Exception:
            pass
        return data
    finally:
        db.close()


def update_task_priority(task_id: str, priority: int) -> bool:
    """
    更新任务优先级
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute("UPDATE tasks SET priority = ? WHERE task_id = ?", (priority, task_id))
        db.conn.commit()
        return cursor.rowcount > 0
    except Exception as e:
        db.conn.rollback()
        logger.error(f"更新任务优先级失败: {e}")
        raise
    finally:
        db.close()


def list_tasks(status: Optional[str] = None, task_type: Optional[str] = None, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
    """
    列出任务（按创建时间降序）
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        sql = "SELECT task_id, task_type, status, total_items, completed_items, success_count, failed_count, priority, callback_url, user_id, exam_id, parameters, created_at, updated_at FROM tasks"
        params: List[Any] = []
        filters: List[str] = []
        if status:
            filters.append("status = ?")
            params.append(status)
        if task_type:
            filters.append("task_type = ?")
            params.append(task_type)
        if filters:
            sql += " WHERE " + " AND ".join(filters)
        sql += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        keys = [
            "task_id","task_type","status","total_items","completed_items","success_count","failed_count",
            "priority","callback_url","user_id","exam_id","parameters","created_at","updated_at"
        ]
        results: List[Dict[str, Any]] = []
        for row in rows:
            d = {k: v for k, v in zip(keys, row)}
            try:
                d["parameters"] = json.loads(d.get("parameters") or "{}")
            except Exception:
                pass
            results.append(d)
        return results
    finally:
        db.close()


def claim_task(task_id: str, worker_id: str) -> bool:
    """
    Worker认领任务，设置worker_id、状态为running、记录开始时间和心跳

    Args:
        task_id: 任务ID
        worker_id: Worker标识

    Returns:
        True if claim successful, False if task already claimed by another worker
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute(
            """
            UPDATE tasks
            SET worker_id = ?, status = 'running',
                started_at = (datetime('now', '+8 hours')),
                heartbeat_at = (datetime('now', '+8 hours'))
            WHERE task_id = ? AND (worker_id IS NULL OR worker_id = ? OR status != 'running')
            """,
            (worker_id, task_id, worker_id)
        )
        db.conn.commit()
        success = cursor.rowcount > 0
        if success:
            logger.info(f"Worker {worker_id} 认领任务 {task_id}")
        else:
            logger.warning(f"任务 {task_id} 已被其他Worker认领或不存在")
        return success
    except Exception as e:
        db.conn.rollback()
        logger.error(f"认领任务失败: {e}")
        raise
    finally:
        db.close()


def update_heartbeat(task_id: str) -> None:
    """
    Worker定期更新心跳，表明任务仍在处理中

    Args:
        task_id: 任务ID
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute(
            """
            UPDATE tasks
            SET heartbeat_at = (datetime('now', '+8 hours'))
            WHERE task_id = ?
            """,
            (task_id,)
        )
        db.conn.commit()
    except Exception as e:
        db.conn.rollback()
        logger.error(f"更新心跳失败: {e}")
        raise
    finally:
        db.close()


def complete_task(task_id: str, error_message: Optional[str] = None) -> None:
    """
    标记任务完成

    Args:
        task_id: 任务ID
        error_message: 如果失败，存储错误信息
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        if error_message:
            cursor.execute(
                """
                UPDATE tasks
                SET status = 'failed',
                    error_message = ?,
                    completed_at = (datetime('now', '+8 hours'))
                WHERE task_id = ?
                """,
                (error_message, task_id)
            )
        else:
            cursor.execute(
                """
                UPDATE tasks
                SET status = 'completed',
                    completed_at = (datetime('now', '+8 hours'))
                WHERE task_id = ?
                """,
                (task_id,)
            )
        db.conn.commit()
        logger.info(f"任务 {task_id} 已标记为 {'failed' if error_message else 'completed'}")
    except Exception as e:
        db.conn.rollback()
        logger.error(f"标记任务完成失败: {e}")
        raise
    finally:
        db.close()


def get_stale_tasks(minutes: int = 10) -> List[Dict[str, Any]]:
    """
    获取僵尸任务（状态为running但超过指定分钟未更新心跳）

    Args:
        minutes: 超时阈值（分钟）

    Returns:
        僵尸任务列表
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute(
            """
            SELECT task_id, task_type, status, total_items, completed_items,
                   worker_id, heartbeat_at, started_at, exam_id, parameters
            FROM tasks
            WHERE status = 'running'
              AND heartbeat_at < datetime('now', '+8 hours', ?)
            """,
            (f"-{minutes} minutes",)
        )
        rows = cursor.fetchall()
        keys = [
            "task_id", "task_type", "status", "total_items", "completed_items",
            "worker_id", "heartbeat_at", "started_at", "exam_id", "parameters"
        ]
        results: List[Dict[str, Any]] = []
        for row in rows:
            d = {k: v for k, v in zip(keys, row)}
            try:
                d["parameters"] = json.loads(d.get("parameters") or "{}")
            except Exception:
                pass
            results.append(d)
        return results
    finally:
        db.close()


def reset_task_to_pending(task_id: str) -> bool:
    """
    将僵尸任务重置为pending状态，以便重新入队

    Args:
        task_id: 任务ID

    Returns:
        True if reset successful
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute(
            """
            UPDATE tasks
            SET status = 'pending',
                worker_id = NULL,
                started_at = NULL,
                heartbeat_at = NULL,
                error_message = 'reset due to stale (zombie) task'
            WHERE task_id = ?
            """,
            (task_id,)
        )
        db.conn.commit()
        success = cursor.rowcount > 0
        if success:
            logger.info(f"僵尸任务 {task_id} 已重置为pending")
        return success
    except Exception as e:
        db.conn.rollback()
        logger.error(f"重置僵尸任务失败: {e}")
        raise
    finally:
        db.close()


def get_task_payload(task_id: str) -> Optional[Dict[str, Any]]:
    """
    获取任务的完整payload参数

    Args:
        task_id: 任务ID

    Returns:
        任务的parameters字段（JSON解析后）
    """
    db = _get_db()
    try:
        cursor = db.conn.cursor()
        cursor.execute("SELECT parameters FROM tasks WHERE task_id = ?", (task_id,))
        row = cursor.fetchone()
        if not row:
            return None
        try:
            return json.loads(row[0] or "{}")
        except Exception:
            return {}
    finally:
        db.close()