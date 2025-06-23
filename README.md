# 智慧阅卷系统 (Intelligent Grading System)

本项目是一个基于人工智能的智慧阅卷系统，专为成人高考等标准化考试设计。系统通过现代化的Streamlit Web界面，结合先进的OCR识别技术和大语言模型评分，实现考试答卷的自动化处理和智能批改。

## 🎯 系统概述

智慧阅卷系统采用模块化设计，支持从答卷图片识别到最终评分的全流程自动化处理。系统能够处理填空题和主观题两种题型，通过智能提示词工程提升识别准确率，并支持数学公式的LaTeX格式化显示。

## ✨ 核心特性

### 🚀 稳定的后台服务架构
- **进程隔离设计**：OCR识别模型运行在独立的后台进程中，彻底解决界面冻结问题
- **服务单例模式**：确保OCR服务在整个应用生命周期中稳定运行
- **自动重启机制**：工作进程异常时自动重启，保证服务可靠性

### 🧠 智能提示词工程
- **题型自适应**：根据题目类型（主观题/填空题）自动选择最优提示词
- **分层提示系统**：为不同题型提供专门优化的识别指令
- **准确率提升**：显著改善对数学公式和复杂答案的识别效果

### 🔧 灵活的模块化架构
- **可插拔OCR模块**：支持本地模型（Qwen2-VL）和云端API两种模式
- **多样化评分器**：支持API调用、本地推理、curl命令等多种评分方式
- **扩展性设计**：便于接入新的模型和评分方法

### 📐 智能LaTeX格式化
- **自动公式检测**：智能识别数学表达式并添加LaTeX定界符
- **格式标准化**：确保复杂公式在Web界面完美渲染
- **OCR后处理**：清理识别结果中的格式错误

### 📋 试卷模板管理
- **JSON配置文件**：通过结构化配置定义试卷内容
- **灵活题型支持**：支持填空题、主观题等多种题型
- **分值设置**：自定义每题分值和评分标准

### 🎛️ 人工审核功能
- **可视化界面**：清晰展示识别结果和评分过程
- **手动编辑**：支持对OCR结果进行人工修正
- **评分审核**：提供最终评分的人工干预能力

## 📂 项目架构

```
xm/
├── 📱 智慧阅卷.py           # Streamlit Web应用主界面
├── 🚀 run.py                # 智能启动脚本（GPU选择、端口检测）
├── 📋 requirements.txt       # Python依赖包列表
├── 📖 README.md              # 项目文档
│
├── 🧠 core/                  # 核心业务逻辑模块
│   ├── 👁️ ocr/               # OCR识别模块
│   │   ├── 🖥️ local/         # 本地OCR服务（进程隔离）
│   │   │   ├── recognizer.py  # OCR客户端接口
│   │   │   ├── service.py     # 服务生命周期管理
│   │   │   └── worker.py      # 后台工作进程
│   │   ├── api_ocr.py        # 云端API模式OCR
│   │   └── base.py           # OCR基类定义
│   │
│   ├── 🎓 graders/           # LLM评分模块
│   │   ├── api_grader.py     # API方式评分
│   │   ├── curl_grader.py    # Curl命令评分
│   │   ├── local_grader.py   # 本地模型评分
│   │   └── base.py           # 评分器基类
│   │
│   ├── 💭 prompts.py         # 智能提示词管理
│   ├── 📊 schemas.py         # 数据模型定义
│   ├── 🖼️ image_processor.py # 图像处理工具
│   └── 📐 layout.py          # 布局分析工具
│
├── 🛠️ utils/                 # 通用工具模块
│   ├── text_processing.py   # 文本后处理（LaTeX格式化）
│   └── __init__.py           # 工具函数导入
│
├── 📁 data/                  # 试卷模板存储
│   ├── 2024.json            # 示例试卷配置
│   └── a4-3xbblue.png       # 界面装饰图片
│
├── 🖼️ input_images/          # 答卷图片输入
│   ├── answer/              # 学生答案图片
│   └── paper/               # 试卷模板图片
│
├── 📊 results/               # 评分结果输出
│   └── *_grading_*.json     # 批改结果文件
│
├── 🔧 pages/                 # Streamlit多页面
│   └── 1_试卷录入.py         # 试卷录入界面
│
└── 🤖 models/                # 本地模型存储目录
```

## 🚀 快速开始

### 1. 环境准备

**系统要求：**
- Python 3.9+
- 建议16GB+内存（本地OCR模式）
- NVIDIA GPU（可选，用于加速推理）

**安装依赖：**
```bash
pip install -r requirements.txt
```

### 2. 配置设置

**创建环境配置文件：**
在项目根目录创建 `.env` 文件：

```env
# API模式配置（可选）
DASHSCOPE_API_KEY="sk-your-api-key-here"
API_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"

# 本地OCR模型配置（可选）
OCR_MODEL_NAME="prithivMLmods/Qwen2-VL-OCR-2B-Instruct"
```

### 3. 数据准备

**试卷模板：**
- 将试卷JSON配置文件放入 `data/` 目录
- 参考 `data/2024.json` 的格式创建新试卷

**答卷图片：**
- 将学生答卷图片按顺序放入 `input_images/answer/` 目录
- 支持 `.jpg`、`.jpeg`、`.png` 格式
- 图片命名建议：`an1.jpg`、`an2.jpg` 等

### 4. 启动系统

**智能启动（推荐）：**
```bash
python run.py
```

智能启动脚本会自动：
- 🔍 检测并选择最佳GPU
- 🌐 查找可用端口
- ⚙️ 验证环境配置
- 📦 检查依赖安装

**手动启动：**
```bash
streamlit run 智慧阅卷.py --server.address 0.0.0.0 --server.port 8501
```

### 5. 使用流程

1. **选择试卷模板**：在侧边栏选择要批改的试卷
2. **配置识别模式**：选择OCR识别方式（本地/API）
3. **选择评分模式**：选择LLM评分方式
4. **开始识别**：点击"开始识别"按钮自动处理所有答卷图片
5. **审核结果**：在主界面查看和编辑识别结果
6. **批量评分**：点击"开始批量阅卷"获得最终评分
7. **查看报告**：在 `results/` 目录查看详细评分报告

## 🛠️ 技术栈

### 前端框架
- **Streamlit** - 现代化Web界面框架
- **PIL/Pillow** - 图像处理库

### 后端架构
- **Python 3.9+** - 核心开发语言
- **Pydantic** - 数据验证和建模
- **Multiprocessing** - 进程隔离管理

### AI模型集成
- **Qwen2-VL-OCR** - 本地OCR识别模型
- **Transformers** - 模型推理框架
- **Torch** - 深度学习后端

### 云端服务
- **阿里云灵积** - API模式OCR和评分
- **HTTP/HTTPX** - API通信协议

### 数据处理
- **JSON** - 配置文件格式
- **Regular Expression** - 文本处理
- **LaTeX** - 数学公式渲染

## 📊 试卷配置格式

```json
{
  "id": "2024",
  "name": "2024年成人高考数学试卷",
  "description": "高等数学综合测试",
  "total_score": 150.0,
  "questions": [
    {
      "id": 1,
      "content": "题目内容（支持LaTeX公式）",
      "standard_answer": "标准答案",
      "score": 5.0,
      "explanation": "评分标准说明",
      "crop_coordinates": {
        "x": 100, "y": 150,
        "width": 200, "height": 80
      },
      "question_type": "fill_blank",  // 或 "subjective"
      "num_blanks": 1  // 所需答案图片数量
    }
  ]
}
```

## 💡 高级功能

### 智能GPU管理
系统支持多GPU环境下的智能调度：
- 自动检测可用GPU
- 优先选择显存占用最低的GPU
- 支持手动指定GPU

### 批量处理能力
- 支持一次性处理整套试卷
- 进度条显示处理状态
- 异常处理和错误恢复

### 结果导出
- JSON格式详细报告
- 包含识别结果、评分详情和时间戳
- 支持历史记录查询

## 🔧 故障排查

### 常见问题

**启动缓慢**
- 首次运行需要下载模型（约2-3GB）
- 建议使用SSD存储和稳定网络连接

**内存不足**
- 本地OCR模式建议16GB+内存
- 可切换到API模式减少资源占用

**识别效果差**
- 检查图片质量和分辨率
- 确认题型设置正确
- 调整裁剪区域坐标

**API调用失败**
- 验证 `.env` 文件中的API密钥
- 检查网络连接和API配额

### 日志调试

启用详细日志：
```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

查看进程状态：
```bash
ps aux | grep python
```

## 🤝 开发贡献

### 代码结构
- **core/**: 核心业务逻辑，遵循SOLID原则
- **utils/**: 通用工具函数，无业务依赖
- **pages/**: Streamlit页面组件

### 扩展指南
1. **新增OCR模型**：继承 `core.ocr.base.BaseRecognizer`
2. **新增评分器**：继承 `core.graders.base.BaseGrader`
3. **新增题型**：修改 `core.schemas.Question` 和提示词

### 代码风格
- 遵循PEP 8编码规范
- 使用类型注解
- 添加详细文档字符串

## 📄 开源协议

本项目采用MIT开源协议，仅供学习和研究使用。

## 🆘 技术支持

如果您在使用过程中遇到问题：

1. **查看日志输出** - 大部分问题可通过日志定位
2. **检查配置文件** - 确认 `.env` 和试卷JSON格式正确
3. **验证依赖版本** - 使用 `pip list` 检查包版本
4. **提交Issue** - 在GitHub上详细描述问题和环境信息

---

> 📧 如需技术支持或商业合作，请通过GitHub Issues联系。

> 🌟 如果这个项目对您有帮助，欢迎给个Star支持！


