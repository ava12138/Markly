from __future__ import annotations
import os
import logging as logger
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from backend import routers
from db import cleanup_expired_sessions
import pathlib
from dotenv import load_dotenv

load_dotenv()
LOCAL_IMAGE_ROOT = os.getenv("LOCAL_IMAGE_ROOT", "/data/lzx/images").rstrip("/")


# --- 生命周期事件 ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时清理会话改为 run_backend.py 只执行一次，这里通过环境开关控制是否跳过
    if os.getenv("RUN_ONCE_CLEANUP_DISABLED", "true").lower() != "true":
        try:
            deleted_count = cleanup_expired_sessions()
            if deleted_count:
                logger.info(f"启动时清理过期会话: {deleted_count} 条")
        except Exception as e:
            logger.warning(f"启动时清理过期会话失败: {e}")

    # 启动Redis任务管理器监控（僵尸任务检测）
    try:
        from core.task_manager import task_manager
        task_manager.start_monitor()
        logger.info("Redis任务监控线程已启动")
    except Exception as e:
        logger.warning(f"启动Redis任务监控失败: {e}")

    yield

    # 关闭Redis任务监控
    try:
        from core.task_manager import task_manager
        task_manager.stop_monitor()
        logger.info("Redis任务监控线程已停止")
    except Exception as e:
        logger.warning(f"停止Redis任务监控失败: {e}")

# --- 应用初始化 ---
app = FastAPI(
    title="智慧阅卷系统后端 API",
    version="1.0.0",
    lifespan=lifespan
)

# --- 中间件 ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 在生产环境中建议配置允许的域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- 静态文件服务 ---
# 挂载图片目录，允许前端通过URL访问图片
# 例如, {LOCAL_IMAGE_ROOT}/exam_1/abc.jpg -> http://<host>/static/exam_1/abc.jpg
app.mount("/static", StaticFiles(directory=LOCAL_IMAGE_ROOT, follow_symlink=True), name="static")


# --- 路由 ---
app.include_router(routers.auth_router)
app.include_router(routers.users_router)
app.include_router(routers.exams_router)
app.include_router(routers.students_router)
app.include_router(routers.images_router)
app.include_router(routers.results_router)
app.include_router(routers.ocr_router)
app.include_router(routers.grade_router)
app.include_router(routers.stats_router)
app.include_router(routers.config_router)
app.include_router(routers.tasks_router)


@app.get("/", summary="API Root", tags=["通用"])
def read_root():
    return {"message": "欢迎使用智慧阅卷系统后端 API"}