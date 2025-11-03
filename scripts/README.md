# Scripts 目录说明

本目录包含智慧阅卷系统的各种辅助脚本，提供数据库管理、图片处理和数据导入等功能。

## 环境配置要求

### 必需的环境变量配置

在运行任何脚本之前，**必须**在项目根目录创建 `.env` 文件并配置以下环境变量：

```bash
# 数据库配置
EXAM_DB_PATH="/data/lzx/db/exam_data.db"

# API 配置（用于 OCR 和智能评分）
DASHSCOPE_API_KEY="your_dashscope_api_key_here"
API_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
FASTAPI_BASE="http://localhost:8000"

# 模型配置
OCR_MODEL_NAME="qwen-vl-plus"
GRADE_MODEL_NAME="qwen-plus"
API_TIMEOUT="60"

# 可选配置
MANUAL_DATA_DIR="/path/to/manual/data"  # import_manual.py 使用
```

### 环境配置检查

运行脚本前可以通过以下方式检查环境配置：

```bash
# 启动 Web 界面检查配置状态
python run.py

# 或直接初始化数据库（会自动检查配置）
python scripts/db_cli.py init
```

## 数据库管理脚本

### db_cli.py - 数据库命令行工具

提供完整的数据库管理功能，包括初始化、数据导入、查看统计和清理等操作。

#### 数据库初始化

```bash
# 初始化数据库（创建所有必要的表）
python scripts/db_cli.py init

# 创建管理员账户
python scripts/db_cli.py init-admin --username admin --password admin123

# 重置特定表（谨慎使用）
python scripts/db_cli.py reset-table --table students --confirm
```

#### 试卷模板导入

```bash
# 从 JSON 文件导入试卷模板
python scripts/db_cli.py import /path/to/exam_template.json

# JSON 文件格式示例：
{
  "exam_id": "Z13GS2",
  "exam_name": "2024年高三数学期末考试",
  "questions": [
    {
      "question_id": 1,
      "question_type": "fill_blank",
      "content": "计算 2+3 = ___",
      "answer": "5",
      "score": 5
    }
  ]
}
```

#### 图片扫描与录入

```bash
# 扫描指定目录并录入答题图片
python scripts/db_cli.py scan /data/lzx/Z13GS2 --exam-id Z13GS2

# 设置图片根目录路径
python scripts/db_cli.py set-img-root /data/lzx/images

# 去重图片记录
python scripts/db_cli.py deduplicate-images Z13GS2
```

#### 数据查看与统计

```bash
# 列出所有考试
python scripts/db_cli.py list

# 查看特定考试的详细信息
python scripts/db_cli.py show Z13GS2

# 列出考试的所有题目
python scripts/db_cli.py show Z13GS2 --questions

# 列出考试的所有学生
python scripts/db_cli.py show Z13GS2 --students

# 查看学生的图片记录
python scripts/db_cli.py show Z13GS2 --images --student 0232011401

# 查看平均分统计
python scripts/db_cli.py show Z13GS2 --average-scores

# 获取学生图片路径
python scripts/db_cli.py show Z13GS2 --get-image-path --student 0232011401 --question 13
```

#### 数据更新与维护

```bash
# 更新学生总分
python scripts/db_cli.py update-scores Z13GS2

# 清理错误的评分记录
python scripts/db_cli.py clear-grading-errors Z13GS2

# 清理不匹配的结果
python scripts/db_cli.py clear-mismatched-results Z13GS2

# 清空评分和评语
python scripts/db_cli.py clear-scores Z13GS2

# 清空错误记录
python scripts/db_cli.py clear-error-records Z13GS2
```

#### 数据清理

```bash
# 清空考试的所有结果数据（保留基础信息）
python scripts/db_cli.py clear Z13GS2 --results

# 完全清空考试数据（包括学生、题目等）
python scripts/db_cli.py clear Z13GS2 --force

# 清空所有数据（危险操作）
python scripts/db_cli.py clear Z13GS2 --data
```

## 图片处理脚本

### cut.py - 图片裁切工具

专门用于处理第13题的复合图片，将其纵向分割为独立的13、14、15题图片。

#### 基本用法

```bash
# 处理默认目录 /data/lzx/Z13GS2
python scripts/cut.py

# 处理指定目录
python scripts/cut.py /path/to/exam/directory

# 处理特定学生的图片
python scripts/cut.py /data/lzx/Z13GS2 --student 0232011401
```

#### 处理逻辑

1. **查找目标文件**：递归搜索所有 `*_13.jpg` 文件
2. **图片备份**：将原图重命名为 `密号_13_b.jpg`
3. **纵向三等分**：
   - 上 1/3 → 新的 `密号_13.jpg`（第13题）
   - 中 1/3 → `密号_14.jpg`（第14题）
   - 下 1/3 → `密号_15.jpg`（第15题）
4. **保持目录结构**：在原目录中生成新文件

#### 处理示例

```bash
# 处理前的文件结构
/data/lzx/Z13GS2/
├── 0232011401_13.jpg
├── 0232011402_13.jpg
└── ...

# 运行裁切脚本
python scripts/cut.py /data/lzx/Z13GS2

# 处理后的文件结构
/data/lzx/Z13GS2/
├── 0232011401_13.jpg      # 新的第13题图片（上1/3）
├── 0232011401_14.jpg      # 第14题图片（中1/3）
├── 0232011401_15.jpg      # 第15题图片（下1/3）
├── 0232011401_13_b.jpg    # 原图备份
├── 0232011402_13.jpg
├── 0232011402_14.jpg
├── 0232011402_15.jpg
├── 0232011402_13_b.jpg
└── ...
```

## 数据导入脚本

### import_manual.py - 人工评分数据导入

用于从 DBF 格式的人工评分文件中导入标准答案和评分数据。

#### 环境配置

```bash
# 在 .env 文件中配置数据目录（可选）
MANUAL_DATA_DIR="/path/to/manual/data"
```

#### 基本用法

```bash
# 导入默认数据目录中的所有 DBF 文件
python scripts/import_manual.py

# 数据目录结构示例
data/
├── Z13GS2.dbf    # 考试ID为 Z13GS2 的人工评分数据
├── Z14GS1.dbf    # 考试ID为 Z14GS1 的人工评分数据
└── ...
```

#### DBF 文件格式要求

DBF 文件应包含以下字段：

- `ksh`：考生号（学生密号）
- `zgtzf`：总分
- `qk`：缺考标记（0=正常，1=缺考）
- `T13`、`T14`等：题目总分（图片题）
- `t13_1`、`t13_2`等：单题分数

#### 导入数据表

导入的数据会存储在以下表中：

- `manual_students`：学生基本信息和总分
- `manual_scores`：详细的题目得分记录

## 完整工作流程示例

### 1. 环境准备

```bash
# 1. 创建 .env 配置文件
cat > .env << EOF
EXAM_DB_PATH="/data/lzx/db/exam_data.db"
DASHSCOPE_API_KEY="your_api_key_here"
API_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
FASTAPI_BASE="http://localhost:8000"
OCR_MODEL_NAME="qwen-vl-plus"
GRADE_MODEL_NAME="qwen-plus"
API_TIMEOUT="60"
EOF

# 2. 初始化数据库
python scripts/db_cli.py init

# 3. 创建管理员账户
python scripts/db_cli.py init-admin --username admin --password admin123
```

### 2. 试卷录入

```bash
# 1. 导入试卷模板
python scripts/db_cli.py import exam_template_Z13GS2.json

# 2. 扫描并录入答题图片
python scripts/db_cli.py scan /data/lzx/Z13GS2 --exam-id Z13GS2

# 3. 处理第13题复合图片
python scripts/cut.py /data/lzx/Z13GS2

# 4. 重新扫描处理后的图片
python scripts/db_cli.py scan /data/lzx/Z13GS2 --exam-id Z13GS2
```

### 3. 数据验证

```bash
# 1. 查看考试基本信息
python scripts/db_cli.py show Z13GS2

# 2. 检查学生和图片数量
python scripts/db_cli.py show Z13GS2 --students
python scripts/db_cli.py show Z13GS2 --images

# 3. 去重和清理
python scripts/db_cli.py deduplicate-images Z13GS2
python scripts/db_cli.py clear-mismatched-results Z13GS2
```

### 4. 人工评分数据导入（可选）

```bash
# 导入人工评分数据用于对比
python scripts/import_manual.py
```

## 注意事项与最佳实践

### 1. 数据安全

- **备份重要**：执行清理操作前务必备份数据库文件
- **权限控制**：确保脚本对数据库和图片目录有适当权限
- **操作记录**：重要操作会记录在 `grading_history` 表中

### 2. 性能优化

- **批量操作**：大量数据处理时使用批量命令
- **并发控制**：避免多个脚本同时操作同一数据库
- **资源监控**：处理大量图片时注意磁盘空间

### 3. 数据一致性

- **题目ID匹配**：确保图片文件名与数据库中的题目ID一致
- **学生密号规范**：保持学生密号格式的一致性
- **定期验证**：使用统计命令定期检查数据完整性

### 4. 故障排除

#### 常见问题

- **环境变量未配置**：检查 `.env` 文件是否存在且配置正确
- **数据库路径错误**：确认 `EXAM_DB_PATH` 指向正确位置
- **图片路径不存在**：使用 `set-img-root` 命令设置正确路径
- **权限不足**：确保对数据库文件和图片目录有读写权限
- **数据库锁定**：确保没有其他进程正在使用数据库

#### 日志查看

```bash
# 脚本运行时会输出详细日志
python scripts/db_cli.py show Z13GS2 2>&1 | tee operation.log

# 查看错误级别的消息
python scripts/db_cli.py show Z13GS2 2>&1 | grep -E "(ERROR|WARNING)"
```

#### 数据恢复

```bash
# 如果数据出现问题，可以重新初始化
python scripts/db_cli.py clear Z13GS2 --force
python scripts/db_cli.py import exam_template_Z13GS2.json
python scripts/db_cli.py scan /data/lzx/Z13GS2 --exam-id Z13GS2
```

## 高级功能

### 自动化脚本

可以创建自动化脚本来简化常用操作：

```bash
#!/bin/bash
# auto_setup_exam.sh - 自动化考试设置脚本

EXAM_ID=$1
IMAGE_DIR=$2

if [ -z "$EXAM_ID" ] || [ -z "$IMAGE_DIR" ]; then
    echo "用法: $0 <exam_id> <image_dir>"
    exit 1
fi

echo "开始设置考试: $EXAM_ID"

# 1. 导入试卷模板
python scripts/db_cli.py import "exam_template_${EXAM_ID}.json"

# 2. 处理图片
python scripts/cut.py "$IMAGE_DIR"

# 3. 扫描图片
python scripts/db_cli.py scan "$IMAGE_DIR" --exam-id "$EXAM_ID"

# 4. 数据清理
python scripts/db_cli.py deduplicate-images "$EXAM_ID"

echo "考试设置完成: $EXAM_ID"
```

### 监控和统计

```bash
# 创建监控脚本
#!/bin/bash
# monitor_exam.sh - 考试数据监控脚本

EXAM_ID=$1

echo "=== 考试 $EXAM_ID 数据统计 ==="
python scripts/db_cli.py show "$EXAM_ID"
echo ""

echo "=== 学生统计 ==="
python scripts/db_cli.py show "$EXAM_ID" --students | wc -l
echo ""

echo "=== 图片统计 ==="
python scripts/db_cli.py show "$EXAM_ID" --images | wc -l
echo ""

echo "=== 平均分统计 ==="
python scripts/db_cli.py show "$EXAM_ID" --average-scores
```