#!/usr/bin/env python3
"""
数据库管理脚本
提供命令行接口管理考试数据库，包括：
- 创建/初始化数据库
- 导入试卷模板
- 扫描并录入答题图片
- 查看数据库状态
- 清理数据
"""

import argparse
import json
import logging
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from db import (
    DB_PATH,
    DatabaseManager,
    batch_update_students_total_score,
    clear_exam_data,
    clear_exam_results,
    clear_mismatched_question_results,
    count_students_per_exam,
    create_user,
    deduplicate_images_for_exam,
    get_average_score_for_question,
    get_average_total_score_for_exam,
    get_exam_paper,
    get_student_question_image,
    get_user_by_username,
    initialize_database,
    list_exam_papers,
    list_images_by_exam,
    list_questions_by_exam,
    list_students,
    reset_table,
    save_exam_paper,
    scan_and_insert_images,
)
from schemas import ExamPaper, Question, UserCreate
from db.misc_repo import clear_scores_and_comments


logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


def cmd_init_db(args):
    """初始化数据库"""
    try:
        initialize_database()
        print("数据库已成功初始化。")
    except Exception as e:
        logger.error(f"数据库初始化失败: {e}", exc_info=True)
        print(f"错误：数据库初始化失败，请查看日志。")


def cmd_import_paper(args):
    """从 JSON 文件导入试卷模板"""
    json_path = Path(args.json)
    if not json_path.is_file():
        print(f"错误: JSON 文件不存在 - {json_path}")
        return
    
    try:
        with json_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        
        exam_paper = ExamPaper(
            id=data["id"],
            name=data["name"],
            description=data.get("description", ""),
            total_score=data["total_score"],
            questions=[Question(**q) for q in data["questions"]]
        )
        
        img_root = args.img_root or ""
        save_exam_paper(exam_paper, img_root_path=img_root)
        print(f"试卷模板已导入: {exam_paper.name} (ID: {exam_paper.id})")
        
    except Exception as e:
        print(f"导入失败: {e}")
        logger.error(f"导入试卷失败: {e}", exc_info=True)


def cmd_scan_images(args):
    """扫描并录入答题图片"""
    exam_id = args.exam_id
    root_path = Path(args.root)
    
    if not root_path.is_dir():
        print(f"错误: 图片根目录不存在 - {root_path}")
        return
    
    db = None
    try:
        db = DatabaseManager(DB_PATH)
        with db.conn:
            scan_and_insert_images(db, exam_id, root_path)
        print(f"图片扫描完成: {exam_id} <- {root_path}")
    except Exception as e:
        print(f"扫描失败: {e}")
        logger.error(f"图片扫描失败: {e}", exc_info=True)
    finally:
        if db:
            db.close()


def cmd_list_papers(args):
    """列出所有试卷模板"""
    papers = list_exam_papers()
    if not papers:
        print("数据库中暂无试卷模板")
        return
    
    print(f"共找到 {len(papers)} 套试卷模板:")
    for paper_id, paper in papers.items():
        print(f"  {paper_id}: {paper.name} ({len(paper.questions)} 题, {paper.total_score} 分)")


def cmd_show_exam(args):
    """显示指定考试的详细信息"""
    exam_id = args.exam_id

    # --- 模式一: 获取特定图片路径 (互斥) ---
    if args.get_image_path:
        if not (args.secret_code and args.question_id):
            print("错误: 使用 --get-image-path 需要同时提供 --secret-code 和 --question-id")
            return
        path = get_student_question_image(exam_id, args.secret_code, args.question_id)
        if path:
            print(f"密号 {args.secret_code} 第 {args.question_id} 题的图片路径：\n{path}")
        else:
            print(f"未找到密号 {args.secret_code} 第 {args.question_id} 题的图片。")
        return

    # --- 模式二: 显示平均分 (互斥) ---
    if args.avg_score:
        if args.question_id:
            avg_score = get_average_score_for_question(exam_id, args.question_id)
            print(f"--- 考试 '{exam_id}' / 题目ID {args.question_id} 平均分 ---")
            print(f"{avg_score:.2f} 分")
        else:
            avg_total_score = get_average_total_score_for_exam(exam_id)
            print(f"--- 考试 '{exam_id}' 总平均分 ---")
            print(f"{avg_total_score:.2f} 分")
        return
        
    # --- 模式三: 列出所有图片 (互斥) ---
    if args.list_images:
        images = list_images_by_exam(exam_id)
        if not images:
            print(f"考试 '{exam_id}' 中没有找到图片记录。")
            return
        
        print(f"--- 考试 '{exam_id}' 的图片列表 (共 {len(images)} 条) ---")
        for img in images[:20]:
            print(f"  密号: {img['secret_code']}, 类型: {img['img_type']:<8}, 题号: {str(img['question_id']):<4}, 路径: {img['img_path']}")
        if len(images) > 20:
            print(f"  ... (共 {len(images)} 条记录)")
        return

    # --- 核心显示逻辑 ---
    
    # 默认显示概览
    paper = get_exam_paper(exam_id)
    if not paper:
        print(f"未找到考试: {exam_id}")
        return
    
    print(f"--- 考试 '{paper.name}' (ID: {paper.id}) 概览 ---")
    print(f"描述: {paper.description}")
    print(f"总分: {paper.total_score}")
    student_count = count_students_per_exam(exam_id)
    print(f"考生数量: {student_count}")
    
    # 根据参数附加显示详细信息
    if args.questions:
        questions = list_questions_by_exam(exam_id)
        print(f"\n--- 题目列表 (共 {len(questions)} 题) ---")
        for q in questions:
            print(f"  ID: {q['question_id']:<3} | 类型: {q['question_type']:<12} | 分数: {q['score']:<5} | 内容: {q['content'][:50]}...")

    if args.students:
        print(f"\n--- 考生列表 (共 {student_count} 人) ---")
        if student_count > 0:
            students = list_students(exam_id, limit=args.limit)
            for student in students:
                print(f"  ID: {student['id']:<5} | 密号: {student['secret_code']:<15} | 总分: {student['total_score']}")
            if args.limit and student_count > args.limit:
                print(f"  ... (仅显示前 {args.limit} 名考生)")


def cmd_update_scores(args):
    """更新考生总分"""
    exam_id = args.exam_id
    
    try:
        count = batch_update_students_total_score(exam_id)
        print(f"已更新 {count} 名学生的总分")
    except Exception as e:
        print(f"更新总分失败: {e}")
        logger.error(f"更新总分失败: {e}", exc_info=True)


def cmd_deduplicate_images(args):
    """为指定考试清理重复的图片记录"""
    exam_id = args.exam_id
    print(f"正在为考试 '{exam_id}' 清理重复图片记录，请稍候...")
    try:
        deleted_count = deduplicate_images_for_exam(exam_id)
        if deleted_count > 0:
            print(f"清理完成！成功删除了 {deleted_count} 条重复记录。")
        else:
            print("没有发现重复的图片记录。")
    except Exception as e:
        print(f"清理重复图片记录时出错: {e}")
        logger.error(f"清理重复图片失败: {e}", exc_info=True)


def cmd_clear_exam(args):
    """清除指定考试的所有数据"""
    exam_id = args.exam_id
    if args.clear_results:
        if not args.force:
            confirm = input(f"警告：此操作将永久删除考试 '{exam_id}' 的所有结果！\n确定要继续吗？(y/N): ")
            if confirm.lower() != 'y':
                print("操作已取消。")
                return
        clear_exam_results(exam_id)
        print(f"考试 '{exam_id}' 的所有结果已成功清除。")
    elif args.clear_data:
        if not args.force:
            confirm = input(f"警告：此操作将永久删除考试 '{exam_id}' 的所有相关数据，包括题目、学生、图片和结果！\n确定要继续吗？(y/N): ")
            if confirm.lower() != 'y':
                print("操作已取消。")
                return
        clear_exam_data(exam_id)
        print(f"考试 '{exam_id}' 的所有题目、学生、图片和结果数据已成功清除。")

    print(f"操作成功完成。")


def cmd_clear_mismatched_results(args):
    """清除指定考试中不匹配的题目结果"""
    exam_id = args.exam_id
    print(f"正在为考试 '{exam_id}' 清理不匹配的题目结果，请稍候...")
    try:
        deleted_count = clear_mismatched_question_results(exam_id)
        if deleted_count > 0:
            print(f"清理完成！成功删除了 {deleted_count} 条不匹配的题目结果记录。")
        else:
            print("没有发现不匹配的题目结果记录。")
    except Exception as e:
        print(f"清理不匹配题目结果时出错: {e}")
        logger.error(f"清理不匹配题目结果失败: {e}", exc_info=True)


def cmd_clear_scores(args):
    """
    清理 results 表中的 score 和 grader_comment 字段。
    支持按分数、题号、学生过滤，默认全部清理。
    """
    exam_id = args.exam_id
    score = args.score
    question_id = args.question_id
    student_id = args.student_id
    dry_run = args.dry_run

    # 先统计将被影响的记录数
    import sqlite3
    where_clauses = ["exam_id = ?"]
    params = [exam_id]
    if score is not None:
        where_clauses.append("score = ?")
        params.append(score)
    if question_id is not None:
        where_clauses.append("question_id = ?")
        params.append(question_id)
    if student_id is not None:
        where_clauses.append("student_id = ?")
        params.append(student_id)
    where_sql = " AND ".join(where_clauses)
    sql_count = f"SELECT COUNT(*) FROM results WHERE {where_sql}"
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute(sql_count, params)
        count = cur.fetchone()[0]
    if dry_run:
        print(f"[Dry Run] 将清理 {count} 条记录（不做实际更改）")
        return
    affected = clear_scores_and_comments(exam_id, score, question_id, student_id)
    print(f"已清理 {affected} 条记录的 score 和 grader_comment 字段。")


def cmd_clear_error_records(args):
    """清理包含错误信息的记录"""
    exam_id = args.exam_id
    question_id = args.question_id
    clear_recognition = args.clear_recognition
    
    print(f"正在为考试 '{exam_id}' 清理包含错误信息的记录...")
    
    try:
        db = DatabaseManager(DB_PATH)
        with db.conn:
            # 构建查询条件
            where_clauses = ["exam_id = ?"]
            params = [exam_id]
            
            if question_id is not None:
                where_clauses.append("question_id = ?")
                params.append(question_id)
            
            # 添加错误信息检测条件
            error_keywords = [
                "cuda out of memory", "out of memory", "memory", "error", 
                "exception", "failed", "cuda", "gpu", "memory"
            ]
            
            # 添加阅卷失败错误检测条件
            grading_error_keywords = [
                "阅卷失败", "API调用失败", "RequestTimeOut", "Request timed out",
                "API响应不是有效的JSON格式", "解析错误", "无法解析JSON"
            ]
            
            error_conditions = []
            for keyword in error_keywords:
                error_conditions.append("recognized_text LIKE ?")
                params.append(f"%{keyword}%")
            
            # 添加对 grader_comment 中阅卷失败错误的检测
            for keyword in grading_error_keywords:
                error_conditions.append("grader_comment LIKE ?")
                params.append(f"%{keyword}%")
            
            where_clauses.append(f"({' OR '.join(error_conditions)})")
            
            where_sql = " AND ".join(where_clauses)
            
            # 先统计将被影响的记录数
            count_sql = f"SELECT COUNT(*) FROM results WHERE {where_sql}"
            cursor = db.conn.execute(count_sql, params)
            count = cursor.fetchone()[0]
            
            if count == 0:
                print("没有发现包含错误信息的记录。")
                return
            
            print(f"发现 {count} 条包含错误信息的记录")
            
            if not args.force:
                confirm = input(f"确定要清理这 {count} 条记录吗？(y/N): ")
                if confirm.lower() != 'y':
                    print("操作已取消。")
                    return
            
            # 执行清理
            if clear_recognition:
                # 同时清除识别内容和评分
                update_sql = f"UPDATE results SET recognized_text = NULL, score = NULL, grader_comment = NULL WHERE {where_sql}"
            else:
                # 只清除评分，保留识别内容
                update_sql = f"UPDATE results SET score = NULL, grader_comment = NULL WHERE {where_sql}"
            
            cursor = db.conn.execute(update_sql, params)
            affected_count = cursor.rowcount
            
            print(f"清理完成！成功清理了 {affected_count} 条包含错误信息的记录。")
            
    except Exception as e:
        print(f"清理错误信息记录时出错: {e}")
        logger.error(f"清理错误信息记录失败: {e}", exc_info=True)
    finally:
        if 'db' in locals():
            db.close()


def cmd_clear_grading_errors(args):
    """专门清理阅卷失败的错误记录"""
    exam_id = args.exam_id
    question_id = args.question_id
    
    print(f"正在为考试 '{exam_id}' 清理阅卷失败的错误记录...")
    
    try:
        db = DatabaseManager(DB_PATH)
        with db.conn:
            # 构建查询条件
            where_clauses = ["exam_id = ?"]
            params = [exam_id]
            
            if question_id is not None:
                where_clauses.append("question_id = ?")
                params.append(question_id)
            
            # 阅卷失败错误关键词
            grading_error_keywords = [
                "阅卷失败", "API调用失败", "RequestTimeOut", "Request timed out",
                "API响应不是有效的JSON格式", "解析错误", "无法解析JSON",
                "Error code: 400", "Error code: 500", "Error code: 429",
                "timeout", "timed out", "网络连接", "API密钥", "服务状态"
            ]
            
            error_conditions = []
            for keyword in grading_error_keywords:
                error_conditions.append("grader_comment LIKE ?")
                params.append(f"%{keyword}%")
            
            where_clauses.append(f"({' OR '.join(error_conditions)})")
            where_sql = " AND ".join(where_clauses)
            
            # 先统计将被影响的记录数
            count_sql = f"SELECT COUNT(*) FROM results WHERE {where_sql}"
            cursor = db.conn.execute(count_sql, params)
            count = cursor.fetchone()[0]
            
            if count == 0:
                print("没有发现阅卷失败的错误记录。")
                return
            
            print(f"发现 {count} 条阅卷失败的错误记录")
            
            if not args.force:
                confirm = input(f"确定要清理这 {count} 条阅卷失败记录吗？(y/N): ")
                if confirm.lower() != 'y':
                    print("操作已取消。")
                    return
            
            # 执行清理 - 只清除评分，保留识别内容
            update_sql = f"UPDATE results SET score = NULL, grader_comment = NULL WHERE {where_sql}"
            cursor = db.conn.execute(update_sql, params)
            affected_count = cursor.rowcount
            
            print(f"清理完成！成功清理了 {affected_count} 条阅卷失败的错误记录。")
            
    except Exception as e:
        print(f"清理阅卷失败记录时出错: {e}")
        logger.error(f"清理阅卷失败记录失败: {e}", exc_info=True)
    finally:
        if 'db' in locals():
            db.close()


def cmd_init_admin(args):
    """初始化管理员账户和批量创建用户"""
    # 检查数据库文件路径
    db_dir = Path(DB_PATH).parent
    if not db_dir.exists():
        print(f"📁 创建数据库目录: {db_dir}")
        db_dir.mkdir(parents=True, exist_ok=True)

    # 初始化数据库结构
    print("🔧 初始化数据库结构...")
    try:
        db_manager = DatabaseManager(DB_PATH)
        db_manager.close()
        print("✅ 数据库结构初始化完成")
    except Exception as e:
        print(f"❌ 数据库初始化失败: {e}")
        return

    # 创建用户
    users = [
        {"username": args.username, "password": args.password, "full_name": "管理员", "role": "admin"},
        {"username": "lzx", "password": "1234", "full_name": "lzx", "role": "teacher"},
        {"username": "dyx", "password": "1234", "full_name": "dyx", "role": "reviewer"},
    ]
    for u in users:
        if get_user_by_username(u["username"]):
            print(f"⚠️  用户 '{u['username']}' 已存在，跳过")
            continue
        user = UserCreate(username=u["username"], password=u["password"], full_name=u["full_name"], role=u["role"])
        result = create_user(user)
        if result:
            print(f"✅ 创建用户: {u['username']} (角色: {u['role']})")
        else:
            print(f"❌ 创建用户失败: {u['username']}")
    print("✅ 管理员和基础用户初始化完成！")


def cmd_reset_table(args):
    """重置指定表"""
    table_name = args.table_name
    reset_table(table_name)
    print(f"表 '{table_name}' 已成功重置。")


def main():
    parser = argparse.ArgumentParser(description="考试数据库管理工具")
    subparsers = parser.add_subparsers(dest="command", help="可用命令")
    
    # init 命令
    init_parser = subparsers.add_parser("init", help="初始化数据库")
    
    # import 命令
    import_parser = subparsers.add_parser("import", help="导入试卷模板")
    import_parser.add_argument("json", help="试卷 JSON 文件路径")
    import_parser.add_argument("--img-root", help="图片根目录（可选）")
    
    # scan 命令
    scan_parser = subparsers.add_parser("scan", help="扫描答题图片")
    scan_parser.add_argument("exam_id", help="考试 ID")
    scan_parser.add_argument("root", help="图片根目录")
    
    # list 命令
    list_parser = subparsers.add_parser("list", help="列出所有试卷")
    
    # show 命令
    show_parser = subparsers.add_parser("show", help="显示考试详情及相关信息")
    show_parser.add_argument("exam_id", help="考试 ID")

    # --- show 命令的各种模式 ---
    show_parser.add_argument("--questions", action="store_true", help="显示本次考试的详细题目列表")
    show_parser.add_argument("--students", action="store_true", help="显示本次考试的详细考生列表")
    show_parser.add_argument("--limit", type=int, help="当使用 --students 时，限制显示的考生数量")
    
    show_parser.add_argument("--list-images", action="store_true", help="列出本次考试的所有图片路径")
    
    show_parser.add_argument("--avg-score", action="store_true", help="显示平均分 (可配合 --question-id 计算单题平均分)")
    
    # --- show 命令中需要额外参数的功能 ---
    # `get-image-path` 功能
    get_image_group = show_parser.add_argument_group('获取学生图片路径 (需同时使用)')
    get_image_group.add_argument("--get-image-path", action="store_true", help="启用获取图片路径功能")
    get_image_group.add_argument("--secret-code", help="学生密号")
    get_image_group.add_argument("--question-id", type=int, help="题号 (可与多个功能配合使用)")

    # deduplicate-images 命令
    dedup_parser = subparsers.add_parser("deduplicate-images", help="清理指定考试的重复图片记录")
    dedup_parser.add_argument("exam_id", help="需要清理的考试 ID")

    # update-scores 命令
    update_scores_parser = subparsers.add_parser("update-scores", help="批量更新考生总分")
    update_scores_parser.add_argument("exam_id", help="考试 ID")
    
    # clear 命令
    clear_parser = subparsers.add_parser("clear", help="清除考试数据")
    clear_parser.add_argument("exam_id", help="考试 ID")
    clear_parser.add_argument("--force", action="store_true", help="跳过确认提示")
    clear_parser.add_argument("--clear-results", action="store_true", help="清除考试结果")
    clear_parser.add_argument("--clear-data", action="store_true", help="清除考试数据")
    
    # clear-mismatched-results 命令
    clear_mismatched_parser = subparsers.add_parser("clear-mismatched-results", help="清理指定考试中不匹配的题目结果")
    clear_mismatched_parser.add_argument("exam_id", help="需要清理的考试 ID")

    # clear-scores 命令
    clear_scores_parser = subparsers.add_parser("clear-scores", help="清理 results 表中的 score 和 grader_comment 字段")
    clear_scores_parser.add_argument("exam_id", help="考试 ID")
    clear_scores_parser.add_argument("--score", type=float, help="仅清理指定分数的记录")
    clear_scores_parser.add_argument("--question-id", type=int, help="仅清理指定题号的记录")
    clear_scores_parser.add_argument("--student-id", type=int, help="仅清理指定学生的记录")
    clear_scores_parser.add_argument("--dry-run", action="store_true", help="仅显示将被清理的记录数，不实际执行")

    # clear-error-records 命令
    clear_error_parser = subparsers.add_parser("clear-error-records", help="清理包含错误信息的记录")
    clear_error_parser.add_argument("exam_id", help="考试 ID")
    clear_error_parser.add_argument("--question-id", type=int, help="仅清理指定题号的记录")
    clear_error_parser.add_argument("--clear-recognition", action="store_true", help="同时清除识别内容")
    clear_error_parser.add_argument("--force", action="store_true", help="跳过确认提示")

    # clear-grading-errors 命令
    clear_grading_parser = subparsers.add_parser("clear-grading-errors", help="专门清理阅卷失败的错误记录")
    clear_grading_parser.add_argument("exam_id", help="考试 ID")
    clear_grading_parser.add_argument("--question-id", type=int, help="仅清理指定题号的记录")
    clear_grading_parser.add_argument("--force", action="store_true", help="跳过确认提示")

    # init-admin 命令
    init_admin_parser = subparsers.add_parser("init-admin", help="初始化管理员和基础用户")
    init_admin_parser.add_argument("--username", default="admin", help="管理员用户名 (默认: admin)")
    init_admin_parser.add_argument("--password", default="1234", help="管理员密码 (默认: 1234)")
    
    # reset-table 命令
    reset_table_parser = subparsers.add_parser("reset-table", help="重置指定表")
    reset_table_parser.add_argument("table_name", help="需要重置的表名")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    # 执行对应命令
    cmd_map = {
        "init": cmd_init_db,
        "import": cmd_import_paper,
        "scan": cmd_scan_images,
        "list": cmd_list_papers,
        "show": cmd_show_exam,
        "update-scores": cmd_update_scores,
        "clear": cmd_clear_exam,
        "deduplicate-images": cmd_deduplicate_images,
        "clear-mismatched-results": cmd_clear_mismatched_results,
        "clear-scores": cmd_clear_scores,
        "clear-error-records": cmd_clear_error_records,
        "clear-grading-errors": cmd_clear_grading_errors,
        "init-admin": cmd_init_admin,
        "reset-table": cmd_reset_table,
    }
    
    cmd_func = cmd_map.get(args.command)
    if cmd_func:
        cmd_func(args)
    else:
        print(f"未知命令: {args.command}")


if __name__ == "__main__":
    main() 