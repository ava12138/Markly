# Scripts 目录说明

本目录包含智慧阅卷系统的各种辅助脚本。

## 数据库管理脚本

### db_cli.py - 数据库命令行工具
提供数据库的命令行操作接口，支持查看、管理和统计功能。

#### 基本用法
```bash
# 查看帮助
python scripts/db_cli.py --help

# 列出所有考试
python scripts/db_cli.py list

# 查看特定考试的详细信息
python scripts/db_cli.py show <exam_id>

# 列出考试的所有学生
python scripts/db_cli.py students <exam_id>

# 查看学生的图片记录
python scripts/db_cli.py images <exam_id> [--student <secret_code>]

# 更新学生总分
python scripts/db_cli.py update-scores <exam_id>

# 清空考试数据
python scripts/db_cli.py clear <exam_id>
```

#### 示例
```bash
# 查看Z13GS2考试信息
python scripts/db_cli.py show Z13GS2

# 查看学生0232011401的所有图片
python scripts/db_cli.py images Z13GS2 --student 0232011401

# 更新Z13GS2所有学生的总分
python scripts/db_cli.py update-scores Z13GS2
```

## 图片处理脚本

### cut.py - 图片裁切工具
用于将13题图片纵向裁切为13、14、15题的独立图片。

#### 基本用法
```bash
# 处理默认目录 /data/lzx/Z13GS2
python scripts/cut.py

# 处理指定目录
python scripts/cut.py /path/to/exam/directory
```

#### 功能说明
- 将原13题图片纵向三等分
- 上1/3保存为新的13题图片
- 中1/3保存为14题图片
- 下1/3保存为15题图片
- 原图重命名为密号_b.jpg作为备份

## 其他脚本

### exam_db_cli.py
考试数据库的高级管理工具，提供批量操作和数据迁移功能。

---

## 注意事项

1. **备份重要**：在执行任何清空或删除操作前，请确保已备份重要数据
2. **路径检查**：确认图片根目录路径正确
3. **权限问题**：确保脚本对目标目录有读写权限
4. **数据一致性**：修改数据库后建议运行一致性检查

## 故障排除

### 常见问题
- **路径不存在**：检查`img_root_path`配置是否正确
- **权限不足**：确保对数据库文件和图片目录有适当权限
- **数据库锁定**：确保没有其他进程正在使用数据库

### 日志查看
脚本运行时会输出详细日志，注意查看ERROR和WARNING级别的消息。 