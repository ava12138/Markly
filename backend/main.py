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
    # 启动时清理会话改为 run_backend.py 只执行一次，这里通过环境开关控制是否跳过
    if os.getenv("RUN_ONCE_CLEANUP_DISABLED", "true").lower() != "true":
        try:
            deleted_count = cleanup_expired_sessions()
            if deleted_count:
                logger.info(f"启动时清理过期会话: {deleted_count} 条")
        except Exception as e:
            logger.warning(f"启动时清理过期会话失败: {e}")

    # 预加载本地OCR模型（与Grader类似，支持启动时预加载控制）
    try:
        enable_local_ocr = os.getenv("ENABLE_LOCAL_GPU", "true").lower() == "true"
        ocr_microservice_disabled = os.getenv("OCR_MICROSERVICE_ENABLED", "true").lower() != "true"
        preload_ocr_on_start = os.getenv("OCR_PRELOAD_ON_START", "true").lower() == "true"
        
        if ocr_microservice_disabled and enable_local_ocr and preload_ocr_on_start:
            from core.ocr.providers.local_service.service import get_ocr_service
            get_ocr_service()
            app.state.local_ocr_service_failed = False
            logger.info("本地OCR服务已在启动阶段预加载完成")
        else:
            app.state.local_ocr_service_failed = True
            if not enable_local_ocr:
                logger.info("已禁用本地GPU (ENABLE_LOCAL_GPU=false)")
            elif not ocr_microservice_disabled:
                logger.info("已启用OCR微服务模式 (OCR_MICROSERVICE_ENABLED=true)")
            elif not preload_ocr_on_start:
                logger.info("已关闭启动时预加载OCR模型 (OCR_PRELOAD_ON_START=false)")
    except Exception as e:
        app.state.local_ocr_service_failed = True
        logger.warning(f"启动时预加载本地OCR模型失败: {e}")

    # 预加载本地阅卷模型（与OCR类似，在启动阶段完成模型加载，避免首次调用等待）
    try:
        enable_local_grader = os.getenv("ENABLE_LOCAL_GRADER", "true").lower() == "true"
        preload_on_start = os.getenv("GRADER_PRELOAD_ON_START", "true").lower() == "true"
        if enable_local_grader and preload_on_start:
            from core.graders import preload_local_grader
            # 可通过环境变量配置模型名/生成长度/并发度，无需在此处显式传参
            preload_local_grader()
            app.state.local_grader_failed = False
            logger.info("本地阅卷器模型已在启动阶段预加载完成")
        else:
            app.state.local_grader_failed = True
            if not enable_local_grader:
                logger.info("已禁用本地阅卷器预加载 (ENABLE_LOCAL_GRADER=false)")
            elif not preload_on_start:
                logger.info("已关闭启动时预加载阅卷模型 (GRADER_PRELOAD_ON_START=false)")
    except Exception as e:
        app.state.local_grader_failed = True
        logger.warning(f"启动时预加载本地阅卷模型失败: {e}")
    
    yield
    
    # 关闭时 - 清理OCR服务资源
    try:
        if os.getenv("OCR_MICROSERVICE_ENABLED", "true").lower() != "true":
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