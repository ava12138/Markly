## 项目架构概述

本项目是一个基于AI的智慧阅卷系统，采用严格的分层架构设计：

```
智慧阅卷系统 (XM)
├── 🌐 Pages层 (pages/)     # Streamlit页面路由层
├── 📱 UI层 (ui/)           # Streamlit界面组件层
├── 🔌 Services层 (services/) # 前端业务逻辑编排层
├── 🔌 Backend层 (backend/) # FastAPI REST服务层
├── 🧠 Core层 (core/)       # 核心底层服务层
├── 🛠️ Utils层 (utils/)     # 通用工具和管理层
└── 📋 Scripts层 (scripts/) # 命令行工具和启动脚本层
```

## 核心架构原则

### 1. 严格分层架构 - 由上到下单向依赖
```
Pages层 → UI层 (页面调用UI组件)
↓         ↓
UI层 → Services层 (UI组件调用业务服务)
↓         ↓
Services层 → Backend层 (业务服务调用后端API)
↓         ↓
Utils层 ← Core层 (核心底层服务)
↓         ↓
Data层 ← Scripts层
```

### 2. 职责分离原则
- **绝对禁止**跨层级胡乱调用
- **绝对禁止**上层直接调用下层的私有实现
- **绝对禁止**绕过既定的接口和抽象层

### 3. 前后端隔离原则
- Frontend 通过 REST API 与 Backend (FastAPI) 通信
- **禁止**前端直接导入后端模块
- **禁止**后端直接操作前端状态

## 各层级详细规范

### 📱 UI层 (ui/) - 纯界面组件层
**作用**: 提供可复用的前端界面组件，仅负责渲染和用户交互

**职责**:
- 界面组件的渲染和布局
- 用户输入的收集和验证
- 界面状态的展示

**使用方法(示例)**:
```python
from pathlib import Path
from utils.session_manager import SessionManager
from ui.grading_components import GradingUIComponents as GradingUI
from ui.auth_components import AuthUIComponents as AuthUI

# 页面入口
def display_page():
    project_root = Path(__file__).parent.parent
    # 统一初始化全局 SessionState（含 ConfigManager）
    SessionManager.initialize_base_session_state(project_root)

    # 侧边栏：试卷选择 + 模型配置
    selected_paper, ocr_mode, grader_mode, start_ocr = GradingUI.create_sidebar()

    # 顶栏：显示当前用户 & 登出按钮
    AuthUI.show_user_info_topbar()

    if selected_paper and start_ocr:
        ...  # 业务逻辑
```

**严格禁止**:
- ❌ 包含任何业务逻辑
- ❌ 直接调用Core层的业务方法
- ❌ 直接访问数据库
- ❌ 处理文件I/O或网络请求

### 🌐 Pages层 (pages/) - 页面路由层
**作用**: 前端应用的页面入口和路由管理

**职责**:
- 页面路由和导航
- 页面级别的状态管理
- 协调UI组件和业务逻辑

**使用方法(示例)**:
```python
from pathlib import Path
from utils.session_manager import SessionManager
from ui.paper_input_components import PaperInputUIComponents as PaperUI
from ui.auth_components import AuthUIComponents as AuthUI

project_root = Path(__file__).parent.parent
SessionManager.initialize_base_session_state(project_root)
SessionManager.initialize_paper_input_page_state()

# 显示用户信息和登出按钮
AuthUI.show_user_info_topbar()

PaperUI.create_paper_input_sidebar()
```

### 🔌 Backend层 (backend/) - REST服务层
**作用**: 提供HTTP API服务，实现前后端分离

**架构**:
```
backend/
├── main.py           # FastAPI应用入口
├── deps.py           # 依赖注入(数据库连接等)
├── schemas.py        # API数据模型(Pydantic)
└── routers/          # 路由分组
    ├── ocr.py        # /ocr/* OCR识别API
    ├── grade.py      # /grade/* 评分API  
    ├── results.py    # /results/* 结果查询API
    ├── exams.py      # /exams/* 试卷管理API
    ├── students.py   # /students/* 学生管理API
    ├── images.py     # /images/* 图片管理API
    ├── auth.py       # /auth/* 用户认证API
    └── users.py      # /users/* 用户管理API
```

**使用方法**:
```python
# 启动后端服务
python scripts/run_backend.py

# 前端调用API示例
from utils.api_client import api_client

# OCR 识别
text = api_client.ocr(
    img_bytes,
    exam_id=exam_paper.id,
    student_id=student['id'],
    question_id=question.id,
    mode="remote",           # remote/api/local 任选
    question_type="subjective"
)

# 智能评分
grade_items = api_client.grade(
    exam_id=exam_paper.id,
    student_id=student['id'],
    answers=[{"question_id": question.id, "answer_text": answer_text}],
    mode=grader_mode,
    user_id=user_id,
)
```

**严格禁止**:
- ❌ Backend直接导入UI组件
- ❌ Frontend直接导入Backend模块  
- ❌ 跨越HTTP边界的对象传递

### 🧠 Core层 (core/) - 核心业务逻辑层
**作用**: 系统的核心业务逻辑，所有重要功能的实现基础

**子模块架构**:
```
core/
├── db/                    # 数据持久化层
│   ├── manager.py         # 数据库连接和事务管理
│   ├── exam_repo.py       # 试卷CRUD操作
│   ├── question_repo.py   # 题目CRUD操作
│   ├── student_repo.py    # 学生CRUD操作
│   ├── image_repo.py      # 图片索引CRUD操作
│   ├── result_repo.py     # 结果CRUD操作
│   ├── user_repo.py       # 用户信息CRUD操作
│   ├── auth_repo.py       # 认证会话管理
│   ├── grading_history_repo.py # 操作历史记录
│   └── misc_repo.py       # 杂项数据操作
├── ocr/                   # OCR识别引擎层
│   ├── providers/         # OCR提供商实现
│   ├── base.py           # OCR抽象基类
│   └── __init__.py       # OCR工厂方法
├── graders/              # 评分引擎层
│   ├── api_grader.py     # API调用评分器
│   ├── local_grader.py   # 本地模型评分器
│   ├── curl_grader.py    # Curl命令评分器
│   ├── fastapi_remote.py # 远程FastAPI评分器
│   └── base.py           # 评分器抽象基类
├── schemas.py            # 核心数据模型
├── prompts.py            # 提示词管理
├── layout.py             # 布局分析工具
└── batch_processor.py    # 批处理引擎
```

**使用方法**:
```python
# 正确：通过 core.db 统一接口访问数据
from core.db import get_exam_paper
exam = get_exam_paper(exam_id)

# 前端调用（Pages/UI层）：通过API客户端
from utils.api_client import api_client

# OCR识别（前端调用后端API）
text = api_client.ocr(
    img_bytes,
    exam_id=exam_paper.id,
    student_id=student['id'],
    question_id=question.id,
    mode="remote",  # remote/api/local
    question_type="subjective"
)

# 智能评分（前端调用后端API）
grade_items = api_client.grade(
    exam_id=exam_paper.id,
    student_id=student['id'],
    answers=[{"question_id": question.id, "answer_text": answer_text}],
    mode=grader_mode,
    user_id=user_id,
)

# 后端内部调用（Backend/Core层）：直接使用高级接口
from core.ocr import perform_ocr
from core.graders import perform_grade
from PIL import Image

# 后端OCR识别
image = Image.open(BytesIO(img_bytes))
text = perform_ocr(image, mode="local", question_type="subjective")

# 后端批量评分
grade_results = perform_grade(
    questions=questions, 
    answers=answers, 
    mode="api", 
    exam_id=exam_id, 
    student_id=student_id
)
```

**严格禁止**:
- ❌ 前端直接调用Core层方法：`perform_ocr()`, `perform_grade()` 等
- ❌ 后端直接操作前端状态：`st.session_state` 等
- ❌ 跨越HTTP边界的对象传递：前端直接导入后端模块
- ❌ 直接实例化具体的OCR或Grader类：`LocalRecognizer()`, `APIGrader()` 等
- ❌ 调用私有方法：`_get_recognizer()`, `_get_grader()` 等

### 🛠️ Utils层 (utils/) - 工具和管理层
**作用**: 提供系统级工具和跨层级的管理功能

**模块列表**:
```
utils/
├── api_client.py              # 后端 HTTP 客户端(同步)
├── backend_client_async.py    # 异步 HTTP 客户端
├── config_manager.py          # 配置管理器 (.env 缓存)
├── session_manager.py         # 会话状态管理器 (统一入口)
├── auth_manager.py            # 用户认证管理器
├── image_manager.py           # 图片管理器
├── text_processor.py          # 文本处理工具
├── gpu_manager.py             # GPU资源管理
└── __init__.py               # 向后兼容的工具函数
```

**使用方法**:
```python
# 配置管理（统一通过SessionManager初始化）
from utils.session_manager import SessionManager
from pathlib import Path

project_root = Path(__file__).parent.parent
SessionManager.initialize_base_session_state(project_root)
config = st.session_state.config_manager
api_key = config.get_api_key()

# 会话状态管理
session_key = SessionManager.get_editable_ocr_text_key(student_id, question_id)

# 用户认证管理
from utils.auth_manager import AuthManager
auth = AuthManager()
if auth.is_authenticated():
    user = auth.get_current_user()
    if auth.has_permission("grading"):
        # 执行阅卷操作
```

### 📋 Scripts层 (scripts/) - 工具脚本层
**作用**: 命令行工具和系统管理脚本

**脚本列表**:
- `db_cli.py`: 数据库命令行工具
- `run_backend.py`: 后端服务启动脚本
- `cut.py`: 图片处理工具

**使用方法**:
```bash
# 数据库管理
python scripts/db_cli.py --help

# 启动后端
python scripts/run_backend.py

# 初始化管理员账户
python scripts/db_cli.py init-admin --username admin --password admin123
```

## 开发规范

### 1. 导入规范
```python
# ✅ 正确的导入方式
from core.schemas import ExamPaper, Question
from utils.session_manager import SessionManager
from ui import GradingUIComponents

# ❌ 错误的导入方式
from core.db.manager import DatabaseManager  # 不应直接导入内部实现
from backend.main import app  # 前端不应导入后端
```

### 2. 日志规范
```python
import logging
logger = logging.getLogger(__name__)

# ✅ 正确的日志记录
logger.info(f"开始处理学生 {student_id} 的答卷")
logger.error(f"OCR识别失败: {error}", exc_info=True)

# ❌ 错误的日志记录
print(f"处理学生答卷")  # 不使用print调试
```

### 3. 函数注释规范
```python
def recognize_student_answer(image_path: Path, question_id: int) -> str:
    """
    识别学生答题内容
    
    Args:
        image_path: 答题图片路径
        question_id: 题目ID
        
    Returns:
        识别出的文本内容
        
    Raises:
        OCRException: OCR识别失败时抛出
    """
    pass
```

### 4. 认证和权限规范
```python
# ✅ 正确的权限检查
from utils.auth_manager import auth_manager

@auth_required  # 使用装饰器进行认证检查
def edit_exam_paper():
    auth = auth_manager
    if not auth.has_permission("teacher"):
        raise PermissionError("需要教师权限")
    # 执行业务逻辑
    
# ✅ 正确的操作历史记录
from core.db import upsert_ocr_result, record_grading_operation
from utils.auth_manager import auth_manager

def update_ocr_result(exam_id: str, student_id: int, question_id: int, old_text: str, new_text: str):
    auth = auth_manager
    user_id = auth.get_current_user_id()

    # 更新结果（同时也记录了操作者）
    upsert_ocr_result(
        exam_id=exam_id,
        student_id=student_id,
        question_id=question_id,
        text=new_text,
        user_id=user_id
    )
    
    # 记录详细的操作历史
    record_grading_operation(
        exam_id=exam_id,
        user_id=user_id,
        student_id=student_id,
        question_id=question_id,
        operation_type="ocr_edit",
        old_value=old_text,
        new_value=new_text
    )

# ❌ 错误的权限检查
def edit_exam_paper():
    # 没有权限检查就直接执行操作
    pass
```

## 文件修改限制

### 严格禁止的操作
1. **❌ 胡乱修改Core层代码**: Core层是系统核心，修改需要充分理解业务逻辑
2. **❌ 胡乱调用私有方法**: 只能调用公开的API和接口  
3. **❌ 胡乱生成新文件**: 新增文件必须符合架构规范和命名约定
4. **❌ 绕过抽象层**: 必须通过既定的接口和工厂方法访问功能
5. **❌ 跨层级直接依赖**: 严格遵循分层架构的依赖方向

### 允许的操作
1. **✅ 通过Repository访问数据**: 使用既定的数据访问层
2. **✅ 通过高级接口调用服务**: 使用perform_ocr等统一接口
3. **✅ 通过Utils管理状态**: 使用SessionManager等管理器
4. **✅ 通过Backend API通信**: 前后端通过HTTP API交互
5. **✅ 扩展现有接口**: 在符合架构规范的前提下扩展功能

## 代码质量要求

### 1. 类型注解
```python
# ✅ 必须使用类型注解
def process_exam_paper(exam_paper: ExamPaper) -> List[Result]:
    pass

# ❌ 不使用类型注解
def process_exam_paper(exam_paper):
    pass
```

### 2. 资源管理
```python
# ✅ 使用上下文管理器
with open(image_path, 'rb') as f:
    image_data = f.read()

# ❌ 不关闭文件
f = open(image_path, 'rb')
image_data = f.read()
```

## 特殊要求

1. **GPU资源管理**: 使用`utils.gpu`模块管理GPU资源，避免重复加载模型
2. **配置管理**: 所有配置通过`ConfigManager`统一管理，不得硬编码
3. **数据库事务**: 数据库操作必须在事务中进行，使用Repository模式
4. **前后端分离**: 严格通过HTTP API通信，不得直接导入对方模块
5. **模型加载**: OCR和Grader模型的加载必须通过统一接口，支持热切换
6. **用户认证**: 所有操作必须通过`AuthManager`进行用户认证和权限检查
7. **操作审计**: 所有数据修改操作必须记录到`grading_history`表中
8. **会话管理**: 用户会话状态通过`user_sessions`表管理，支持自动过期
9. **角色权限**: 严格按照admin/teacher/reviewer三级权限体系控制功能访问
