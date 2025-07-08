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
| created_by | INTEGER FK | 创建用户ID，关联 users 表 |
| updated_by | INTEGER FK | 最后更新用户ID，关联 users 表 |
| created_at | TIMESTAMP | 创建时间，默认当前时间 |
| updated_at | TIMESTAMP | 更新时间，默认当前时间 |
| **UNIQUE (exam_id, student_id, question_id)** | | 三者组合唯一，避免重复写入 |

## 6. users（用户表）
| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INTEGER PK | 自增主键 |
| username | TEXT UNIQUE | 用户名，必须唯一 |
| password_hash | TEXT | 密码哈希值 |
| full_name | TEXT | 真实姓名，可为空 |
| role | TEXT | 用户角色：`admin`/`teacher`/`reviewer` |
| is_active | BOOLEAN | 是否激活，默认 TRUE |
| created_at | TIMESTAMP | 创建时间，默认当前时间 |
| updated_at | TIMESTAMP | 更新时间，默认当前时间 |

### 用户角色说明
- **admin（管理员）**：全部功能访问权限，包括用户管理
- **teacher（教师）**：阅卷 + 试卷录入权限
- **reviewer（评阅员）**：仅阅卷权限

## 7. user_sessions（用户会话表）
| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INTEGER PK | 自增主键 |
| user_id | INTEGER FK | 关联用户ID |
| session_token | TEXT UNIQUE | 会话令牌，用于认证 |
| expires_at | TIMESTAMP | 过期时间 |
| created_at | TIMESTAMP | 创建时间，默认当前时间 |

## 8. grading_history（阅卷历史表）
| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INTEGER PK | 自增主键 |
| exam_id | TEXT FK | 所属考试 |
| student_id | INTEGER FK | 学生ID |
| question_id | INTEGER FK | 题目ID |
| user_id | INTEGER FK | 操作用户ID |
| operation_type | TEXT | 操作类型：`ocr_edit`/`manual_grade`/`ai_grade` |
| old_value | TEXT | 变更前的文本内容 |
| new_value | TEXT | 变更后的文本内容 |
| old_score | REAL | 变更前的分数 |
| new_score | REAL | 变更后的分数 |
| operation_timestamp | TIMESTAMP | 操作时间，默认当前时间 |

### 操作类型说明
- **ocr_edit**：OCR识别结果编辑
- **manual_grade**：手动评分操作
- **ai_grade**：AI自动评分操作

## 核心约束
1. 所有外键均开启 `ON DELETE CASCADE`，删除考试将自动清理下属数据。
2. 通过 **相对路径** 记录图片，可灵活迁移至其他机器。
3. 用户认证与权限控制：
   - 所有操作需要用户登录认证
   - 基于角色的访问控制（RBAC）
   - 会话令牌管理用户状态
4. 操作审计与历史追踪：
   - 所有 OCR 编辑和评分操作自动记录历史
   - 支持操作前后对比和回溯
   - 提供完整的审计日志
5. 系统工作流程：
   1. 用户登录 → 身份验证 → 获取访问权限
   2. `images` 取出图片 → OCR → 写 `recognized_text` → 记录操作历史
   3. 调用大模型评分 → 更新 `score` 与 `grader_comment` → 记录评分历史
   4. 用户手动修正 → 更新结果 → 记录修正历史

## sqlite_sequence表管理说明

`sqlite_sequence`表是SQLite自动创建的系统表，用于跟踪自增主键(AUTOINCREMENT)的当前值。

### 表内容特点
- 每个使用AUTOINCREMENT的表都会在此表中有一条记录
- 记录格式：(table_name, sequence_value)
- 该表会随着数据操作不断更新，但**不会无限增长**

### 增长特性
- **记录数量固定**：只有使用AUTOINCREMENT的表数量那么多条记录
- **不会无限增长**：每个表只有一条记录，更新现有记录而非插入新记录
- 本系统中预期记录数：约6-8条（对应users、students、images、results等表）

### 管理建议
1. **无需手动管理**：SQLite自动维护，一般情况下无需人工干预
2. **监控方法**：可通过`SELECT * FROM sqlite_sequence;`查看当前状态
3. **重置方法**（谨慎操作）：
   ```sql
   -- 重置特定表的自增值（会影响后续插入的ID）
   UPDATE sqlite_sequence SET seq = 0 WHERE name = 'table_name';
   
   -- 删除表时自动清理对应记录
   DROP TABLE table_name;  -- 会自动删除sqlite_sequence中的记录
   ```
4. **备份注意**：备份数据库时sqlite_sequence表会一同备份，确保自增值的连续性

## 数据库关系图
```
exams (1) ──┬─→ (N) questions
            ├─→ (N) students  
            ├─→ (N) images
            └─→ (N) results
                     ↑
users (1) ──────┬──→ (N) user_sessions
                ├──→ (N) results (created_by/updated_by)
                └──→ (N) grading_history
```

### 图片命名规则与类型映射
系统根据文件名后缀自动判断图片类型：

| 文件名格式 | img_type | question_id | 说明 |
| --- | --- | --- | --- |
| `密号_0.jpg` | `info` | `0` | 学生信息图片 |
| `密号_<数字>.jpg` | `answer` | `<数字>` | 答题图片，数字为题号 |
| `密号_a.jpg` | `card_a` | `NULL` | 横向答题卡 |
| `密号_c.jpg` | `card_c` | `NULL` | 纵向答题卡 |

**注意**：图片后缀信息已包含在`img_path`中，无需单独存储。系统自动解析目录层级和文件名，提取学生密号、题号等信息。
