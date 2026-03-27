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
    exam_exists,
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
    export_exam_scores_to_csv,
    export_total_score_diff_to_txt,
)
from schemas import ExamPaper, Question, UserCreate
from db.misc_repo import clear_results_by_question_and_score, update_question_fields, update_questions_from_json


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
        # 确保数据库连接与表结构已准备好
        db = DatabaseManager(DB_PATH)

        # 扫描前记录当前图片数量
        before_count = len(list_images_by_exam(exam_id))

        # 执行扫描入库（内部已使用 UNIQUE + INSERT OR IGNORE 防重复）
        processed_count = scan_and_insert_images(exam_id, root_path)

        # 扫描后记录图片数量，用差值表示新增条数
        after_count = len(list_images_by_exam(exam_id))
        new_count = max(after_count - before_count, 0)
        skipped_count = max(processed_count - new_count, 0)

        print(f"图片扫描完成: {exam_id} <- {root_path}")
        print(f"扫描总数: {processed_count}，新增: {new_count}，已存在跳过: {skipped_count}")
    except Exception as e:
        logger.error(f"扫描图片失败: {e}", exc_info=True)
        print(f"错误：扫描图片失败，请查看日志。")
    finally:
        if db:
            db.close()


def cmd_list_papers(args):
    """列出所有试卷"""
    try:
        papers = list_exam_papers()
        if not papers:
            print("暂无试卷记录。")
            return
        print("试卷列表：")
        for p in papers:
            print(f"- {p.id}: {p.name}")
    except Exception as e:
        logger.error(f"列出试卷失败: {e}", exc_info=True)
        print("错误：无法列出试卷，请查看日志。")


def cmd_show_exam(args):
    """显示考试详情及相关信息"""
    exam_id = args.exam_id

    # 如果有 --questions 标记，则显示题目列表
    if args.questions:
        try:
            questions = list_questions_by_exam(exam_id)
            if not questions:
                print(f"考试 {exam_id} 没有题目。")
                return
            print(f"考试 {exam_id} 的题目列表：")
            for q in questions:
                print(f"- 题号 {q.id} | 分值 {q.score} | 类型 {q.question_type}")
            return
        except Exception as e:
            logger.error(f"显示题目失败: {e}", exc_info=True)
            print("错误：无法显示题目，请查看日志。")
            return

    # 如果有 --students 标记，则显示学生列表
    if args.students:
        try:
            students = list_students(exam_id)
            if not students:
                print(f"考试 {exam_id} 没有学生。")
                return
            print(f"考试 {exam_id} 的学生列表：")
            # 如果指定了 --limit，则限制显示数量
            display_count = args.limit if args.limit else len(students)
            for s in students[:display_count]:
                print(f"- ID {s.id} | 考生号 {s.secret_code} | 总分 {s.total_score}")
            return
        except Exception as e:
            logger.error(f"显示学生失败: {e}", exc_info=True)
            print("错误：无法显示学生，请查看日志。")
            return

    # 如果有 --list-images 标记，则显示图片列表
    if args.list_images:
        try:
            images = list_images_by_exam(exam_id)
            if not images:
                print(f"考试 {exam_id} 没有图片。")
                return
            print(f"考试 {exam_id} 的图片列表：")
            for img in images:
                print(f"- 学生ID {img.student_id} | 题号 {img.question_id} | 路径 {img.file_path}")
            return
        except Exception as e:
            logger.error(f"显示图片失败: {e}", exc_info=True)
            print("错误：无法显示图片，请查看日志。")
            return

    # 如果有 --avg-score 标记，则显示平均分（可选 question_id 参数）
    if args.avg_score:
        try:
            if args.question_id:
                avg = get_average_score_for_question(exam_id, args.question_id)
                print(f"考试 {exam_id} 题号 {args.question_id} 的平均分: {avg}")
            else:
                avg_total = get_average_total_score_for_exam(exam_id)
                print(f"考试 {exam_id} 的平均总分: {avg_total}")
            return
        except Exception as e:
            logger.error(f"计算平均分失败: {e}", exc_info=True)
            print("错误：无法计算平均分，请查看日志。")
            return

    # `get-image-path` 功能
    if args.get_image_path:
        secret_code = args.secret_code
        question_id = args.question_id
        if not secret_code or not question_id:
            print("错误：获取图片路径需要同时提供 --secret-code 和 --question-id")
            return
        try:
            img_path = get_student_question_image(exam_id, secret_code, question_id)
            if img_path:
                print(f"图片路径: {img_path}")
            else:
                print("未找到对应的图片记录。")
        except Exception as e:
            logger.error(f"获取图片路径失败: {e}", exc_info=True)
            print("错误：无法获取图片路径，请查看日志。")
            return


def cmd_update_scores(args):
    """批量更新考生总分"""
    exam_id = args.exam_id
    db = None
    try:
        db = DatabaseManager(DB_PATH)
        # 计算并更新所有学生的总分
        updated_count = batch_update_students_total_score(exam_id)
        print(f"已更新 {updated_count} 个学生的总分。")
    except Exception as e:
        logger.error(f"更新总分失败: {e}", exc_info=True)
        print("错误：更新总分失败，请查看日志。")
    finally:
        if db:
            db.close()


def cmd_set_img_root(args):
    """更新指定考试的图片根目录(img_root_path)"""
    exam_id = args.exam_id
    img_root = args.img_root
    db = None
    try:
        db = DatabaseManager(DB_PATH)
        sql = "UPDATE exams SET img_root_path = ? WHERE exam_id = ?"
        db.conn.execute(sql, (img_root, exam_id))
        db.conn.commit()
        print(f"已更新考试 {exam_id} 的图片根目录为: {img_root}")
    except Exception as e:
        logger.error(f"更新图片根目录失败: {e}", exc_info=True)
        print("错误：更新图片根目录失败，请查看日志。")
    finally:
        if db:
            db.close()


def cmd_deduplicate_images(args):
    """清理指定考试的重复图片记录"""
    exam_id = args.exam_id
    try:
        removed_count = deduplicate_images_for_exam(exam_id)
        print(f"清理完成: 删除了 {removed_count} 条重复图片记录。")
    except Exception as e:
        logger.error(f"清理重复图片失败: {e}", exc_info=True)
        print("错误：清理重复图片失败，请查看日志。")


def cmd_clear_exam(args):
    """清除考试数据"""
    exam_id = args.exam_id
    clear_results = args.clear_results
    clear_data = args.clear_data
    force = args.force

    if not force:
        print("警告: 此操作将永久删除数据！")
        print("- 若使用 --clear-results，将删除指定考试的结果数据 (results)")
        print("- 若使用 --clear-data，将删除指定考试的学生、图片及其他相关数据")
        confirm = input("确认继续？(y/N): ")
        if confirm.lower() != 'y':
            print("操作已取消。")
            return

    try:
        if clear_results:
            clear_exam_results(exam_id)
            print(f"已清除考试 {exam_id} 的结果数据。")
        if clear_data:
            clear_exam_data(exam_id)
            print(f"已清除考试 {exam_id} 的基础数据。")
        if not clear_results and not clear_data:
            print("未指定清除范围，请使用 --clear-results 或 --clear-data。")
    except Exception as e:
        logger.error(f"清除数据失败: {e}", exc_info=True)
        print("错误：清除数据失败，请查看日志。")


def cmd_clear_mismatched_results(args):
    """清理指定考试中不匹配的题目结果"""
    exam_id = args.exam_id
    try:
        affected = clear_mismatched_question_results(exam_id)
        print(f"清理完成: 共清除了 {affected} 条记录。")
    except Exception as e:
        logger.error(f"清理不匹配结果失败: {e}", exc_info=True)
        print("错误：清理失败，请查看日志。")


def cmd_clear_scores(args):
    """清理 results 表中的 score 和 grader_comment 字段"""
    exam_id = args.exam_id
    score = args.score
    question_id = args.question_id
    student_id = args.student_id
    dry_run = args.dry_run

    db = None
    try:
        db = DatabaseManager(DB_PATH)
        if dry_run:
            # 显示将被清理的记录数
            sql_count = "SELECT COUNT(*) FROM results WHERE exam_id = ?"
            params = [exam_id]
            if score is not None:
                sql_count += " AND score = ?"
                params.append(score)
            if question_id is not None:
                sql_count += " AND question_id = ?"
                params.append(question_id)
            if student_id is not None:
                sql_count += " AND student_id = ?"
                params.append(student_id)
            count = db.conn.execute(sql_count, tuple(params)).fetchone()[0]
            print(f"将清理 {count} 条记录 (dry-run)")
            return
        
        # 实际清理
        sql = "UPDATE results SET score = NULL, grader_comment = NULL WHERE exam_id = ?"
        params = [exam_id]
        if score is not None:
            sql += " AND score = ?"
            params.append(score)
        if question_id is not None:
            sql += " AND question_id = ?"
            params.append(question_id)
        if student_id is not None:
            sql += " AND student_id = ?"
            params.append(student_id)
        cursor = db.conn.execute(sql, tuple(params))
        affected = cursor.rowcount
        # 提交事务，确保修改生效
        db.conn.commit()
        print(f"已清理 {affected} 条记录。")
    except Exception as e:
        logger.error(f"清理分数失败: {e}", exc_info=True)
        print("错误：清理失败，请查看日志。")
    finally:
        if db:
            db.close()


def cmd_clear_error_records(args):
    """清理包含错误信息的记录"""
    exam_id = args.exam_id
    question_id = args.question_id
    clear_recognition = args.clear_recognition
    force = args.force

    if not force:
        print("警告: 此操作将永久删除错误记录！")
        confirm = input("确认继续？(y/N): ")
        if confirm.lower() != 'y':
            print("操作已取消。")
            return

    try:
        affected = clear_results_by_question_and_score(exam_id, question_id, score=None, clear_recognition=clear_recognition)
        print(f"已清理 {affected} 条错误记录。")
    except Exception as e:
        logger.error(f"清理错误记录失败: {e}", exc_info=True)
        print("错误：清理失败，请查看日志。")


def cmd_clear_grading_errors(args):
    """专门清理阅卷失败的错误记录"""
    exam_id = args.exam_id
    question_id = args.question_id
    force = args.force

    if not force:
        print("警告: 此操作将永久删除阅卷失败的记录！")
        confirm = input("确认继续？(y/N): ")
        if confirm.lower() != 'y':
            print("操作已取消。")
            return

    db = None
    try:
        db = DatabaseManager(DB_PATH)
        sql = (
            "UPDATE results SET score = NULL, grader_comment = NULL WHERE exam_id = ? AND question_id = ? AND (grader_comment LIKE '%阅卷失败%' OR grader_comment LIKE '%批量生成失败%')"
        )
        cursor = db.conn.execute(sql, (exam_id, question_id))
        db.conn.commit()
        print(f"已清理 {cursor.rowcount} 条阅卷失败的错误记录。")
    except Exception as e:
        logger.error(f"清理阅卷失败记录失败: {e}", exc_info=True)
        print("错误：清理失败，请查看日志。")
        print("错误：清理失败，请查看日志。")
    finally:
        if db:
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
    logger.info(f"正在重置表: {table_name}")
    reset_table(table_name)
    logger.info(f"表 {table_name} 已重置")


def cmd_update_question(args):
    """更新题目字段"""
    try:
        if args.json_file:
            # 从JSON文件批量更新
            json_path = Path(args.json_file)
            if not json_path.exists():
                logger.error(f"JSON文件不存在: {json_path}")
                return
            
            with open(json_path, 'r', encoding='utf-8') as f:
                json_data = json.load(f)
            
            logger.info(f"从JSON文件更新题目: {json_path}")
            results = update_questions_from_json(json_data)
            
            # 显示更新结果
            success_count = sum(1 for r in results if r['success'])
            total_count = len(results)
            
            logger.info(f"更新完成: {success_count}/{total_count} 个题目更新成功")
            
            for result in results:
                if result['success']:
                    logger.info(f"✓ 题目 {result['question_id']} 更新成功，字段: {result['updated_fields']}")
                else:
                    error_msg = result.get('error', '未知错误')
                    logger.error(f"✗ 题目 {result['question_id']} 更新失败: {error_msg}")
        
        else:
            # 从命令行参数更新单个题目
            exam_id = args.exam_id
            question_id = args.question_id
            
            # 构建要更新的字段字典
            fields = {}
            if args.content is not None:
                fields['content'] = args.content
            if args.standard_answer is not None:
                fields['standard_answer'] = args.standard_answer
            if args.score is not None:
                fields['score'] = args.score
            if args.question_type is not None:
                fields['question_type'] = args.question_type
            if args.num_blanks is not None:
                fields['num_blanks'] = args.num_blanks
            if args.explanation is not None:
                fields['explanation'] = args.explanation
            if args.crop_coordinates is not None:
                # 解析JSON格式的crop_coordinates
                try:
                    fields['crop_coordinates'] = json.loads(args.crop_coordinates)
                except json.JSONDecodeError:
                    logger.error("crop_coordinates必须是有效的JSON格式")
                    return
            
            if not fields and not getattr(args, 'from_json', None):
                logger.error("没有提供要更新的字段")
                return
            
            logger.info(f"更新题目: exam_id={exam_id}, question_id={question_id}, fields={list(fields.keys())}")
            
            # 检查是否提供了from_json参数
            json_file_path = getattr(args, 'from_json', None)
            json_fields = getattr(args, 'json_fields', None)
            
            # 如果指定了json_fields，将其转换为列表
            if json_fields:
                json_fields = [field.strip() for field in json_fields.split(',')]
            
            success = update_question_fields(exam_id, question_id, fields, json_file_path, json_fields)
            
            if success:
                logger.info("题目更新成功")
            else:
                logger.error("题目更新失败")
    
    except Exception as e:
        logger.error(f"更新题目时发生错误: {e}")


def cmd_short_comments(args):
    """统计并保存 results 表中 grader_comment 字符数小于5 的 student_id，题号限定 16/17/18"""
    exam_id = args.exam_id
    output_file = Path(args.output) if getattr(args, 'output', None) else Path.cwd() / f"short_comments_{exam_id}.txt"

    qids = [16, 17, 18]
    db = None
    try:
        db = DatabaseManager(DB_PATH)
        sql = """
        SELECT question_id, student_id
        FROM results
        WHERE exam_id = ?
          AND question_id IN (16,17,18)
          AND LENGTH(TRIM(COALESCE(grader_comment, ''))) < 5
        ORDER BY question_id, student_id
        """
        rows = db.conn.execute(sql, (exam_id,)).fetchall()
        qid_to_ids = {qid: [] for qid in qids}
        for qid, student_id in rows:
            qid_to_ids[qid].append(student_id)
        # 去重并排序
        for q in qids:
            ids = sorted(set(qid_to_ids.get(q, [])))
            qid_to_ids[q] = ids

        # 写入文件
        output_file.parent.mkdir(parents=True, exist_ok=True)
        with output_file.open('w', encoding='utf-8') as f:
            for q in qids:
                f.write(f"{q}-student_id:\n")
                if qid_to_ids[q]:
                    f.write(",".join(map(str, qid_to_ids[q])) + "\n")
                else:
                    f.write("\n")
        print(f"已保存统计结果到文件: {output_file}")
        for q in qids:
            print(f"题号 {q}: {len(qid_to_ids[q])} 个学生")
    except Exception as e:
        print(f"统计短评学生ID失败: {e}")
        logger.error(f"统计短评学生ID失败: {e}", exc_info=True)
    finally:
        if db:
            db.close()


def cmd_export_scores(args):
    """导出指定考试的主观题成绩到 CSV"""
    exam_id = args.exam_id
    output = Path(args.output) if getattr(args, 'output', None) else Path.cwd() / f"scores_{exam_id}.csv"
    try:
        stats = export_exam_scores_to_csv(exam_id, str(output))
        print(f"导出完成: {output}")
        print(f"行数: {stats.get('exported', 0)}，缺失分数行: {stats.get('missing_score_rows', 0)}")
    except Exception as e:
        print(f"导出失败: {e}")
        logger.error(f"导出考试 {exam_id} 主观题成绩失败: {e}", exc_info=True)


def cmd_export_diff(args):
    """导出 manual_students 与 students 的总分分差到 TXT"""
    exam_id = args.exam_id
    output = Path(args.output) if getattr(args, 'output', None) else Path.cwd() / f"score_diff_{exam_id}.txt"
    try:
        stats = export_total_score_diff_to_txt(exam_id, str(output))
        print(f"导出完成: {output}")
        print(f"行数: {stats.get('exported', 0)}，缺人工总分: {stats.get('missing_manual', 0)}")
    except Exception as e:
        print(f"导出失败: {e}")
        logger.error(f"导出考试 {exam_id} 分差失败: {e}", exc_info=True)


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
    
    # set-img-root 命令
    set_img_root_parser = subparsers.add_parser("set-img-root", help="更新指定考试的图片根目录(img_root_path)")
    set_img_root_parser.add_argument("exam_id", help="考试 ID")
    set_img_root_parser.add_argument("img_root", help="图片根目录绝对路径（例如：/data/lzx/images/Z13GS2）")
    set_img_root_parser = subparsers.add_parser("set-img-root", help="更新指定考试的图片根目录(img_root_path)")
    set_img_root_parser.add_argument("exam_id", help="考试 ID")
    set_img_root_parser.add_argument("img_root", help="图片根目录的绝对路径")
    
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
    
    # update-question 命令
    update_question_parser = subparsers.add_parser("update-question", help="更新题目字段")
    
    # 创建互斥组：要么使用JSON文件，要么使用命令行参数
    update_group = update_question_parser.add_mutually_exclusive_group(required=True)
    update_group.add_argument("--json-file", help="从JSON文件批量更新题目")
    
    # 命令行参数更新（需要exam_id和question_id）
    update_group.add_argument("--exam-id", help="试卷ID（用于单个题目更新）")
    
    # 当使用--exam-id时，question_id是必需的
    update_question_parser.add_argument("--question-id", type=int, help="题目ID（用于单个题目更新）")
    
    # 从JSON文件匹配内容的选项
    update_question_parser.add_argument("--from-json", help="从指定JSON文件匹配题目内容（与--exam-id配合使用）")
    update_question_parser.add_argument("--json-fields", help="指定从JSON中提取的字段列表，用逗号分隔（如：content,score）。如果不指定，则提取所有可用字段")
    
    # 可更新的字段
    update_question_parser.add_argument("--content", help="题目内容")
    update_question_parser.add_argument("--standard-answer", help="标准答案")
    update_question_parser.add_argument("--score", type=float, help="题目分数")
    update_question_parser.add_argument("--question-type", help="题目类型")
    update_question_parser.add_argument("--num-blanks", type=int, help="空格数量")
    update_question_parser.add_argument("--explanation", help="题目解释")
    update_question_parser.add_argument("--crop-coordinates", help="裁剪坐标（JSON格式）")

    # 注册 short-comments 子命令
    short_comments_parser = subparsers.add_parser("short-comments", help="统计题号16/17/18中grader_comment<5的学生ID并保存")
    short_comments_parser.add_argument("exam_id", help="考试 ID")
    short_comments_parser.add_argument("--output", help="输出txt文件路径（默认: 当前目录 short_comments_<exam_id>.txt）")

    # 注册 export 子命令
    export_parser = subparsers.add_parser("export", help="导出指定考试的主观题成绩到 CSV")
    export_parser.add_argument("exam_id", help="考试 ID")
    export_parser.add_argument("--output", help="输出CSV文件路径（默认: 当前目录 scores_<exam_id>.csv）")

    # 注册 export-diff 子命令
    export_diff_parser = subparsers.add_parser("export-diff", help="导出 manual_students 与 students 的总分分差到 TXT")
    export_diff_parser.add_argument("exam_id", help="考试 ID")
    export_diff_parser.add_argument("--output", help="输出TXT文件路径（默认: 当前目录 score_diff_<exam_id>.txt）")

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
        "set-img-root": cmd_set_img_root,
        "clear": cmd_clear_exam,
        "deduplicate-images": cmd_deduplicate_images,
        "clear-mismatched-results": cmd_clear_mismatched_results,
        "clear-scores": cmd_clear_scores,
        "clear-error-records": cmd_clear_error_records,
        "clear-grading-errors": cmd_clear_grading_errors,
        "init-admin": cmd_init_admin,
        "reset-table": cmd_reset_table,
        "update-question": cmd_update_question,
        "short-comments": cmd_short_comments,
        "export": cmd_export_scores,
        "export-diff": cmd_export_diff,
        "set-img-root": cmd_set_img_root,
    }
    
    cmd_func = cmd_map.get(args.command)
    if cmd_func:
        cmd_func(args)
    else:
        print(f"未知命令: {args.command}")


if __name__ == "__main__":
    main()