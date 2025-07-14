from __future__ import annotations
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend import routers

# --- 生命周期事件 ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时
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
                import logging
                logger = logging.getLogger(__name__)
                logger.info("OCR 服务已停止")
                
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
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
app.include_router(routers.control_router)

@app.get("/", summary="API Root", tags=["通用"])
def read_root():
    return {"message": "欢迎使用智慧阅卷系统后端 API"} 