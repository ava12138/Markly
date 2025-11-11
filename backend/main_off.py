from __future__ import annotations
import os
import logging as logger
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from backend import routers
import pathlib
from dotenv import load_dotenv

load_dotenv()
LOCAL_IMAGE_ROOT = os.getenv("LOCAL_IMAGE_ROOT", "/data/lzx/public_images").rstrip("/")


# --- 应用初始化 ---
app = FastAPI(
    title="智慧阅卷系统后端 API",
    version="1.0.1"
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
# 将本地图片根目录 LOCAL_IMAGE_ROOT 映射到 /static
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