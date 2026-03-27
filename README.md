# 智慧阅卷系统（Intelligent Grading System）

面向成人高考等标准化考试的智能阅卷系统。以 Streamlit 为前端、FastAPI 为后端，结合 OCR 与大语言模型完成答卷识别、人工审核与批量评分。

## 架构特点

本系统实现了**模型加载与业务逻辑的完全解耦**：
- FastAPI 只负责接收请求、写入数据库、推送 Redis 队列
- 模型推理全部由 Worker 进程处理
- 支持本地 transformer 模型或 vLLM 远程推理

---

## 系统架构

```
┌─────────────────────────────────────────────────────────────────┐
│                        智慧阅卷系统架构                           │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐         │
│  │  Streamlit  │    │   FastAPI   │    │   Workers   │         │
│  │   Frontend  │───▶│   Backend   │───▶│  (OCR/Grade)│         │
│  └─────────────┘    └─────────────┘    └─────────────┘         │
│         │                  │                   │                 │
│         │                  ▼                   ▼                 │
│         │           ┌─────────────┐    ┌─────────────┐          │
│         │           │    Redis    │    │   SQLite    │          │
│         │           │   Queue     │◀───│   持久化    │          │
│         │           └──────┬──────┘    └─────────────┘          │
│         │                  │                                 │                 │
│         │                  │      ┌─────────────────┐          │
│         │                  └─────▶│  vLLM Server   │          │
│         │                         │  (按需加载)    │          │
│         │                         └─────────────────┘          │
└─────────────────────────────────────────────────────────────────┘
```

### 核心组件

| 组件 | 职责 | 启动方式 |
|------|------|----------|
| Redis | 任务队列 | `redis-server` |
| vLLM | 模型推理服务 | 手动启动（可选） |
| Workers | 任务执行器 | `python scripts/run_workers.py` |
| FastAPI | REST API | `python run_backend.py` |
| Streamlit | 前端界面 | `python run.py` |

---

## 项目结构

```
xm/
├── run.py                     # 前端启动脚本（Streamlit）
├── run_backend.py             # 后端启动脚本（FastAPI + Uvicorn）
├── backend/                   # FastAPI 后端（REST API）
│   ├── main.py
│   ├── deps.py
│   └── routers/
├── services/                  # 前端服务层
├── pages/                     # Streamlit 页面
├── core/                      # 核心模块
│   ├── ocr/                   # OCR（本地 transformer）
│   ├── graders/               # 评分器
│   │   ├── __init__.py       # perform_grade 统一入口
│   │   ├── local_grader.py    # 本地 GPU 评分器
│   │   ├── api_grader.py      # API 评分器
│   │   └── langgraph_grading.py  # vLLM 多智能体评分
│   ├── prompts/               # Prompt 模板
│   ├── vllm_client.py         # vLLM HTTP 客户端
│   └── task_manager.py         # Redis 任务管理器
├── workers/                    # Worker 进程
│   ├── ocr_worker.py          # OCR Worker（本地 transformer）
│   ├── grade_worker.py        # Grader Worker（本地 GPU）
│   ├── vllm_grader_worker.py  # vLLM Grader Worker
│   └── vllm_ocr_worker.py     # vLLM OCR Worker
├── db/                        # SQLite 仓储层
└── scripts/
    └── run_workers.py          # Worker 启动脚本
```

---

## 启动流程

### 必须启动的服务

#### 1. Redis（必须）

```bash
# 启动 Redis
redis-server

# 或使用 systemctl
systemctl start redis
```

#### 2. vLLM 模型服务（可选 - 使用 vLLM 时）

```bash
# ===========================================
# vLLM 多实例部署（推荐）
# ===========================================

# 卡2: Qwen3-4B (PRM Grader) - 端口 8002
CUDA_VISIBLE_DEVICES=2 python -m vllm.entrypoints.openai.api_server \
    --model /data/lzx/model/Qwen3-4B-Instruct-2507 \
    --served-model-name qwen3-4b-prm \
    --port 8002 \
    --gpu-memory-utilization 0.5 \
    --max-model-len 8192

# 卡2: Qwen3-1.7B (Non-PRM/Router/Explorer/QA) - 端口 8001
CUDA_VISIBLE_DEVICES=2 python -m vllm.entrypoints.openai.api_server \
    --model /data/lzx/model/Qwen3-1.7B \
    --served-model-name qwen3-1.7b \
    --port 8001 \
    --gpu-memory-utilization 0.3 \
    --max-model-len 4096

# 卡6: Nanonets-OCR (OCR) - 端口 8003
CUDA_VISIBLE_DEVICES=6 python -m vllm.entrypoints.openai.api_server \
    --model /data/lzx/model/Nanonets-OCR2-3B \
    --served-model-name nanonets-ocr \
    --port 8003 \
    --gpu-memory-utilization 0.85 \
    --max-model-len 8192
```

#### 3. Workers（必须）

```bash
# ===========================================
# Worker 启动脚本
# ===========================================

# 纯 vLLM 模式（推荐 - 不占用 GPU）
python scripts/run_workers.py \
    --worker vllm \
    --vllm-url http://localhost:8001/v1 \
    --prm-url http://localhost:8002/v1 \
    --ocr-url http://localhost:8003/v1

# 混合模式（本地 OCR + vLLM Grader）
python scripts/run_workers.py \
    --worker mixed \
    --gpu 0 \
    --vllm-url http://localhost:8001/v1

# 仅启动 vLLM Grader Worker
python scripts/run_workers.py --worker vllm --vllm-url http://localhost:8001/v1

# 仅启动 OCR Worker（本地 transformer，需要 GPU）
python scripts/run_workers.py --worker ocr --gpu 0

# 仅启动 Grader Worker（本地 GPU）
python scripts/run_workers.py --worker grade --gpu 0
```

#### 4. FastAPI 后端（必须）

```bash
python run_backend.py
```

#### 5. Streamlit 前端（必须）

```bash
python run.py
```

---

## 启动顺序

```
1. redis-server          # 必须
2. vLLM 模型服务         # 可选（使用 vLLM 时）
3. Workers              # 必须
4. python run_backend.py # 必须
5. python run.py         # 必须
```

---

## 部署模式

### 模式一：纯 vLLM（推荐）

```
┌─────────────────────────────────────────────────────┐
│  Redis → Workers → FastAPI → Streamlit             │
│                    ↓                                 │
│              vLLM Server (GPU)                      │
│         端口 8001/8002/8003                          │
└─────────────────────────────────────────────────────┘
```

- FastAPI、Workers 解耦
- 模型推理全部在 vLLM 上
- GPU 资源按需加载/卸载

### 模式二：混合模式

```
┌─────────────────────────────────────────────────────┐
│  Redis → Workers → FastAPI → Streamlit             │
│                    ↓                                 │
│         Workers (本地 GPU) + vLLM Server            │
└─────────────────────────────────────────────────────┘
```

- OCR 使用本地 GPU transformer
- 评分使用 vLLM

### 模式三：全本地

```
┌─────────────────────────────────────────────────────┐
│  Redis → Workers → FastAPI → Streamlit             │
│                    ↓                                 │
│              Workers (本地 GPU)                      │
│           transformer 模型加载到 GPU                │
└─────────────────────────────────────────────────────┘
```

- 不使用 vLLM
- Workers 直接加载 transformer 模型

---

## 评分流程

### 填空题

```
学生答案 → simple_answer_match 正则匹配 → 评分结果
```

不调用任何模型，直接正则匹配。

### 主观题

```
学生答案 → Router Agent → [Non-PRM Grader / PRM Grader] → QA Agent → 评分结果
```

---

## LangGraph 多智能体流程

```
START ──▶ Solution Explorer ──▶ Router Agent ──┬──▶ Non-PRM Grader ──┐
                                               │                     │
                                               └──▶ PRM Grader ───────┤
                                                                      │
                                                             QA Agent ▼
                                                                │
                                                               END
```

| Agent | 职责 | 模型 |
|-------|------|------|
| Solution Explorer | 解法空间生成（备课） | Qwen3-1.7B |
| Router Agent | 判断是否需要PRM | Qwen3-1.7B |
| Non-PRM Grader | 快速标准评分 | Qwen3-1.7B |
| PRM Grader | 细粒度分步评分 | Qwen3-4B |
| QA Agent | 质量审核 | Qwen3-1.7B |

---

## 环境变量配置

```bash
# .env

# Redis
REDIS_URL=redis://localhost:6379/0

# vLLM API
VLLM_GRADER_API_URL=http://localhost:8001/v1
VLLM_PRM_API_URL=http://localhost:8002/v1
VLLM_OCR_API_URL=http://localhost:8003/v1
VLLM_API_KEY=EMPTY

# FastAPI
FASTAPI_BASE=http://127.0.0.1:8088
BACKEND_PORT=8088

# 数据库
EXAM_DB_PATH=/data/lzx/db/exam_data.db
LOCAL_IMAGE_ROOT=/data/lzx/images
```

---

## 目录说明

| 目录 | 说明 |
|------|------|
| `backend/` | FastAPI 服务层，按功能域拆分路由 |
| `services/` | 前端服务层封装后端 API |
| `pages/` | Streamlit 多页面实现 |
| `core/` | 算法与核心能力（OCR、评分器、提示词、任务编排） |
| `workers/` | 独立 Worker 进程 |
| `db/` | 仓储层（Repository 模式），SQLite 访问 |
| `utils/` | 通用工具库 |
| `scripts/` | 辅助脚本 |
