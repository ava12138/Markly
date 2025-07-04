# 数据库设计说明

> 适用于 **智慧阅卷系统** 的 SQLite 数据库。每场考试（`exam_id`）拥有独立的图片根目录与考生集合，支持三层目录结构的图片管理，所有数据通过外键严格关联，确保完整性且易于扩展。

## ⚠️ 重要：题号与图片文件名对应关系

**关键约定：** `questions.question_id` 必须与图片文件名中的题号数字严格一致！

### 对应关系说明
- 数据库中 `questions` 表的 `question_id` 字段记录题目的实际题号
- 图片文件命名：`密号_题号.jpg`，如 `0232011401_13.jpg`
- **系统依赖此对应关系进行图片检索和OCR识别**

### 示例对照
| 题目内容开头 | question_id | 对应图片文件 |
| --- | --- | --- |
| "12．设 S _ { n } 为等差数列..." | `12` | `密号_12.jpg` |
| "13．已知 α 为第一象限角..." | `13` | `密号_13.jpg` |
| "14. 在下图的 4 * 4 方格表..." | `14` | `密号_14.jpg` |

### 试卷录入注意事项
1. **手动设置题号**：在试卷录入界面，每个题目都可以手动设置 `question_id`
2. **避免重复**：系统会检查题号是否已存在，防止重复
3. **智能推荐**：添加新题目时，系统会推荐下一个可用题号
4. **验证提醒**：界面会显示当前已使用的题号列表

## 1. exams（试卷/考试表）
| 字段 | 类型 | 说明 |
| --- | --- | --- |
| exam_id | TEXT PK | 考试标识，与 JSON 里的 `id` 字段一致 |
| name | TEXT | 考试名称 |
| description | TEXT | 描述，可为空 |
| total_score | REAL | 总分 |
| img_root_path | TEXT | **当前考试对应的图片根目录**，示例：`/data/lzx/Z13GS2` |

## 2. questions（题目信息表）
| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INTEGER PK | 自增主键 |
| exam_id | TEXT FK | 所属考试 |
| question_id | INTEGER | 题号（同一试卷内唯一） |
| content | TEXT | 题干 |
| standard_answer | TEXT | 标准答案（可空） |
| score | REAL | 该题分值 |
| question_type | TEXT | 题型，如 `fill_blank`/`subjective` 等 |
| num_blanks | INTEGER | 填空数（客观题用） |
| explanation | TEXT | 解析（可空） |
| crop_coordinates | TEXT | 题目图片裁剪坐标 JSON 字符串 |

## 3. students（考生表）
| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INTEGER PK | 自增主键 |
| exam_id | TEXT FK | 所属考试 |
| secret_code | TEXT | 学生密号 |
| total_score | REAL | 该考生在该考试中的总分，默认为0 |
| **UNIQUE (exam_id, secret_code)** | | 确保同一考试内密号唯一 |

## 4. images（图片路径表）
| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INTEGER PK | 自增主键 |
| exam_id | TEXT FK | 所属考试 |
| student_id | INTEGER FK | 所属学生 |
| img_type | TEXT | `info` / `answer` / `card_a` / `card_c` |
| level1_dir | TEXT | 第一层目录（如 "10"） |
| level2_dir | TEXT | 第二层目录（如 "1024"） |
| question_id | INTEGER | 题号，0表示学生信息图片，数字表示具体题号 |
| img_path | TEXT | **相对 `img_root_path` 的路径**，保证可移植 |

### 目录结构说明
图片按三层目录结构组织：
```
/data/lzx/Z13GS2/          # img_root_path (存储在 exams 表)
  ├── 10/                  # level1_dir 
  │   ├── 1024/            # level2_dir
  │   │   ├── 0232011401_0.jpg     # 学生信息图片 (img_type=info)
  │   │   ├── 0232011401_13.jpg    # 第13题答题图片 (img_type=answer)
  │   │   ├── 0232011401_16.jpg    # 第16题答题图片 (img_type=answer)
  │   │   ├── 0232011401_a.jpg     # 横向答题卡 (img_type=card_a)
  │   │   └── 0232011401_c.jpg     # 纵向答题卡 (img_type=card_c)
  │   └── 1025/
  │       └── ...
  └── 11/
      └── ...
```

## 5. results（识别与阅卷结果表）
| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INTEGER PK | 自增主键 |
| exam_id | TEXT FK | 所属考试 |
| student_id | INTEGER FK | 学生 |
| question_id | INTEGER FK | 题目 |
| recognized_text | TEXT | OCR 识别结果 |
| score | REAL | 阅卷得分 |
| grader_comment | TEXT | 给分理由 / 评语 |
| **UNIQUE (exam_id, student_id, question_id)** | | 三者组合唯一，避免重复写入 |

## 核心约束
1. 所有外键均开启 `ON DELETE CASCADE`，删除考试将自动清理下属数据。
2. 通过 **相对路径** 记录图片，可灵活迁移至其他机器。
3. `results` 表含 OCR 与阅卷信息，系统流程：
   1. `images` 取出图片 → OCR → 写 `recognized_text`。
   2. 调用大模型评分 → 更新 `score` 与 `grader_comment`。

### 图片命名规则与类型映射
系统根据文件名后缀自动判断图片类型：

| 文件名格式 | img_type | question_id | 说明 |
| --- | --- | --- | --- |
| `密号_0.jpg` | `info` | `0` | 学生信息图片 |
| `密号_<数字>.jpg` | `answer` | `<数字>` | 答题图片，数字为题号 |
| `密号_a.jpg` | `card_a` | `NULL` | 横向答题卡 |
| `密号_c.jpg` | `card_c` | `NULL` | 纵向答题卡 |

**注意**：图片后缀信息已包含在`img_path`中，无需单独存储。系统自动解析目录层级和文件名，提取学生密号、题号等信息。

## 考生总分管理

系统支持自动计算和管理考生总分：

### 总分计算逻辑
- 系统根据`results`表中该考生的所有已阅卷题目分数自动求和
- 只统计`score`字段不为空的题目
- 计算结果存储在`students.total_score`字段中

### 相关API函数
```python
from core.db import update_student_total_score, get_student_total_score, calculate_and_update_student_total_score

# 手动设置学生总分
update_student_total_score('exam_id', student_id, 85.5)

# 获取学生总分
score = get_student_total_score('exam_id', student_id)

# 自动计算并更新学生总分（推荐）
total = calculate_and_update_student_total_score('exam_id', student_id)
```

### 使用场景
1. **阅卷完成后**：调用`calculate_and_update_student_total_score`自动计算总分
2. **批量更新**：使用命令行工具`python scripts/exam_db_cli.py update-scores <exam_id>`
3. **查看成绩**：在`list_students`和`show`命令的输出中包含总分信息
4. **成绩统计**：基于`students.total_score`进行排名、分析等操作 