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


# --- 生命周期事件 ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时
    # 清理一次过期会话，避免库中滞留
    try:
        deleted_count = cleanup_expired_sessions()
        if deleted_count:
            logger.info(f"启动时清理过期会话: {deleted_count} 条")
    except Exception as e:
        logger.warning(f"启动时清理过期会话失败: {e}")

    if os.getenv("ENABLE_LOCAL_GPU", "true").lower() == "true":
        try:
            from core.ocr.providers.local_service.service import get_ocr_service
            get_ocr_service()
            app.state.local_ocr_service_failed = False
        except ImportError:
            app.state.local_ocr_service_failed = True
    
    yield
    
    # 关闭时 - 清理OCR服务资源
    try:
        if os.getenv("ENABLE_LOCAL_GPU", "true").lower() == "true":
            if not getattr(app.state, 'local_ocr_service_failed', False):
                from core.ocr.providers.local_service.service import get_ocr_service
                service = get_ocr_service()
                service.stop_service()
                logger.info("OCR 服务已停止")
                
    except Exception as e:
        logger.error(f"应用关闭时清理资源失败: {e}", exc_info=True)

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
# 例如, /data/lzx/db/exam_1/abc.jpg -> http://<host>/static/exam_1/abc.jpg
app.mount("/static", StaticFiles(directory="/data/lzx/public_images", follow_symlink=True), name="static")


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