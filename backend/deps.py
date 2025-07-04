from __future__ import annotations

"""backend.deps
FastAPI Depends 工具：统一提供数据库会话等。当前项目使用 core.db.manager.DatabaseManager
的短连接模式，本依赖主要示范用，可在迁移 PostgreSQL 时改造。
"""

from contextlib import contextmanager
from typing import Generator

from core.db.manager import DatabaseManager
from core.db import DB_PATH


@contextmanager
def _session_scope():
    db = DatabaseManager(DB_PATH)
    try:
        yield db.conn
    finally:
        db.close()


def get_db() -> Generator:  # type: ignore[return-value]
    """FastAPI Depends: 提供 SQLite 连接，会在请求结束后自动关闭。"""
    with _session_scope() as conn:
        yield conn 