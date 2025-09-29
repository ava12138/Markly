## 智慧阅卷系统（Intelligent Grading System）

面向成人高考等标准化考试的智能阅卷系统。以 Streamlit 为前端、FastAPI 为后端，结合 OCR 与大语言模型完成答卷识别、人工审核与批量评分。

## 项目结构

```
xm/
├── run.py                     # 前端智能启动脚本（端口自适应，启动 Streamlit）
├── run_backend.py             # 后端智能启动脚本（GPU 选择、OCR 预热、Uvicorn）
├── backend/                   # FastAPI 后端（REST API）
│   ├── main.py                # 应用入口与路由注册
│   ├── deps.py                # 依赖注入（数据库会话等）
│   ├── schemas.py             # 接口层 Pydantic 模型
│   └── routers/               # 路由分组（功能域 REST 接口）
│       ├── auth.py            # 认证与会话
│       ├── users.py           # 用户管理
│       ├── exams.py           # 试卷管理
│       ├── students.py        # 学生信息
│       ├── images.py          # 图片索引/上传
│       ├── ocr.py             # OCR 识别
│       ├── grade.py           # 阅卷评分
│       ├── results.py         # 结果查询与修订
│       ├── stats.py           # 统计数据
│       ├── tasks.py           # 任务编排
│       └── config.py          # 配置查询
├── services/                  # 前端服务层（API 封装与业务编排）
│   ├── api_client.py          # 统一 HTTP 客户端
│   ├── auth_service.py        # 认证与令牌管理
│   ├── exam_service.py        # 试卷服务
│   ├── grading_service.py     # 阅卷服务
│   ├── ocr_service.py         # OCR 服务
│   ├── result_service.py      # 结果服务
│   ├── stats_service.py       # 统计服务
│   ├── task_service.py        # 任务服务
│   └── ...
├── pages/                     # Streamlit 前端多页面
│   ├── 1_数据面板.py
│   ├── 2_阅卷审核.py
│   ├── 3_质检对比.py
│   ├── 4_人工阅卷.py
│   ├── 5_试卷录入.py
│   └── 6_用户管理.py
├── core/                      # 核心能力模块
│   ├── ocr/                   # OCR 提供者与本地服务封装
│   ├── graders/               # 评分器（API/本地/vLLM 等）
│   ├── layout.py              # 布局/区域分析
│   ├── image_manager.py       # 图像管理与处理
│   ├── prompts.py             # 提示词与模板
│   └── task_manager.py        # 批处理与任务编排
├── db/                        # 数据访问与仓储层（SQLite）
│   ├── manager.py             # 连接与事务管理
│   ├── exam_repo.py           # 试卷仓储
│   ├── question_repo.py       # 题目仓储
│   ├── student_repo.py        # 学生仓储
│   ├── image_repo.py          # 图片记录
│   ├── result_repo.py         # 识别/评分结果 UPSERT
│   ├── user_repo.py           # 用户仓储
│   ├── auth_repo.py           # 会话与令牌
│   ├── grading_history_repo.py# 操作审计
│   └── stats_repo.py          # 统计报表
├── utils/                     # 通用工具
│   ├── file_utils.py          # 文件/路径
│   ├── gpu_utils.py           # GPU 探测与选择
│   ├── image_utils.py         # 图像工具
│   └── text_utils.py          # 文本/正则/LaTeX
├── scripts/                   # 脚本工具（数据构建、评测、导入等）
│   ├── build_ocr_dataset.py
│   ├── eval_ocr_accuracy.py
│   ├── db_cli.py
│   └── ...
├── data/                      # 示例配置与资源
├── ui/                        # UI 资源（若有）
├── schemas.py                 # 通用数据模型与类型
├── database.md                # 数据库说明
├── db_schema.md               # 数据库结构文档
└── 智慧阅卷-登录.py           # Streamlit 入口界面
```

## 目录说明（要点）

- **backend**：FastAPI 服务层，按功能域拆分路由，向前端提供统一的 REST API。
- **services**：前端服务层封装后端 API，进行轻量业务编排，供 `pages` 直接调用。
- **pages**：Streamlit 多页面实现，覆盖数据看板、识别审核、人工阅卷、试卷录入与用户管理等功能。
- **core**：算法与核心能力，包括 OCR、评分器、布局/图像处理、提示词与任务编排等。
- **db**：仓储层（Repository 模式），封装 SQLite 访问与事务，提供按实体划分的 CRUD 接口。
- **utils**：通用工具库（文件、GPU、图像与文本处理）。
- **scripts**：辅助脚本（数据集构建、评测与导入等）。
- 其余文档与配置文件用于数据库与业务说明。

## 启动说明（简述）

- **run.py（前端）**：
  - 自动查找可用端口（默认从 8501 起），在该端口启动 Streamlit；
  - 统一在项目根目录启动 `智慧阅卷-登录.py`，并在控制台展示本机与局域网访问地址。

- **run_backend.py（后端）**：
  - 自动选择空闲 GPU（基于 `utils/gpu_utils.py`）并设置 `CUDA_VISIBLE_DEVICES`；
  - 预热 `OCRService` 后台进程，注册信号实现优雅关闭；
  - 启动 Uvicorn（应用 `backend.main:app`），端口取自环境变量 `BACKEND_PORT`（默认 8088）。


