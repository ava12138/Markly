from __future__ import annotations

"""backend.main
FastAPI 主入口，统一注册路由、中间件，并提供 `app` 供 Uvicorn / Gunicorn 调用。
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import api_router

# 创建 FastAPI 实例
app = FastAPI(title="XM Backend API", version="1.0.0")

# CORS 设置：按需修改
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境建议配置允许域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册子路由
app.include_router(api_router)


@app.get("/ping", tags=["Utility"], summary="健康检查")
async def ping():
    """健康检查端点，K8s / 负载均衡可用。"""
    return {"msg": "pong"} 