"""
数据库管理模块
负责创建 SQLite 数据库、插入题目信息以及扫描考生答题图片目录，将图片路径与学生信息写入数据库。
"""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from schemas import ExamPaper  # 用于类型检查与IDE补全

logger = logging.getLogger(__name__)


class DatabaseManager:
    """SQLite 数据库管理类"""

    def __init__(self, db_path: Path | str = "exam_data.db") -> None:
        """初始化数据库连接并确保必要的表存在。

        Args:
            db_path: 数据库文件路径，如未指定默认为当前工作目录下的 ``exam_data.db``。
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.execute("PRAGMA foreign_keys = ON")

        # 调整顺序：先创建表，后进行迁移检查
        self._create_tables()
        self._check_and_migrate_database(self.conn.cursor())

        logger.debug("DatabaseManager 初始化完成，数据库连接已建立。")

    # ---------------------------------------------------------
    #               表结构定义
    # ---------------------------------------------------------
    def _create_tables(self) -> None:
        """创建数据库表结构（如果不存在）。"""
        cursor = self.conn.cursor()
        
        # exams 表
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS exams (
                exam_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT,
                total_score REAL,
                img_root_path TEXT
            );
            """
        )

        # questions 表
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id TEXT NOT NULL,
                question_id INTEGER NOT NULL,
                content TEXT NOT NULL,
                standard_answer TEXT,
                score REAL,
                question_type TEXT,
                num_blanks INTEGER,
                explanation TEXT,
                crop_coordinates TEXT,
                FOREIGN KEY (exam_id) REFERENCES exams (exam_id) ON DELETE CASCADE
            );
            """
        )

        # students 表
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id TEXT NOT NULL,
                secret_code TEXT NOT NULL,
                total_score REAL DEFAULT 0,
                UNIQUE (exam_id, secret_code),
                FOREIGN KEY (exam_id) REFERENCES exams (exam_id) ON DELETE CASCADE
            );
            """
        )

        # images 表
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id TEXT NOT NULL,
                student_id INTEGER NOT NULL,
                img_type TEXT NOT NULL,
                level1_dir TEXT,
                level2_dir TEXT,
                question_id INTEGER,
                img_path TEXT NOT NULL,
                UNIQUE (exam_id, img_path),
                FOREIGN KEY (exam_id) REFERENCES exams (exam_id) ON DELETE CASCADE,
                FOREIGN KEY (student_id) REFERENCES students (id) ON DELETE CASCADE
            );
            """
        )

        # results 表 (已修正)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id TEXT NOT NULL,
                student_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                recognized_text TEXT,
                score REAL,
                grader_comment TEXT,
                created_by INTEGER,
                updated_by INTEGER,
                created_at TIMESTAMP DEFAULT (datetime('now', '+8 hours')),
                updated_at TIMESTAMP DEFAULT (datetime('now', '+8 hours')),
                UNIQUE (exam_id, student_id, question_id),
                FOREIGN KEY (exam_id) REFERENCES exams (exam_id) ON DELETE CASCADE,
                FOREIGN KEY (student_id) REFERENCES students (id) ON DELETE CASCADE,
                FOREIGN KEY (created_by) REFERENCES users (id),
                FOREIGN KEY (updated_by) REFERENCES users (id)
            );
            """
        )

        # users 表
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT,
                role TEXT NOT NULL DEFAULT 'reviewer',
                is_active BOOLEAN NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT (datetime('now', '+8 hours')),
                updated_at TIMESTAMP DEFAULT (datetime('now', '+8 hours'))
            );
            """
        )

        # user_sessions 表
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS user_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                session_token TEXT UNIQUE NOT NULL,
                expires_at TIMESTAMP NOT NULL,
                created_at TIMESTAMP DEFAULT (datetime('now', '+8 hours'))
            );
            """
        )

        # grading_history 表
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS grading_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id TEXT NOT NULL,
                student_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                operation_type TEXT NOT NULL,
                old_value TEXT,
                new_value TEXT,
                old_score REAL,
                new_score REAL,
                operation_timestamp TIMESTAMP DEFAULT (datetime('now', '+8 hours'))
            );
            """
        )

        # manual_students 表（用于人工阅卷数据导入与质量对比）
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS manual_students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id TEXT NOT NULL,
                secret_code TEXT NOT NULL,
                total_score REAL,
                absent INTEGER,
                UNIQUE (exam_id, secret_code)
            );
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_manual_students_exam_secret
            ON manual_students (exam_id, secret_code);
            """
        )

        # manual_scores 表（用于人工阅卷数据导入与质量对比）
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS manual_scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id TEXT NOT NULL,
                secret_code TEXT NOT NULL,
                question_id TEXT NOT NULL,
                score REAL,
                score_type TEXT,
                raw_col TEXT
            );
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_manual_scores_exam_secret_q
            ON manual_scores (exam_id, secret_code, question_id);
            """
        )

        # tasks 表（异步任务状态持久化）
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                task_type TEXT NOT NULL,
                status TEXT NOT NULL,
                total_items INTEGER DEFAULT 0,
                completed_items INTEGER DEFAULT 0,
                success_count INTEGER DEFAULT 0,
                failed_count INTEGER DEFAULT 0,
                priority INTEGER DEFAULT 2,
                callback_url TEXT,
                user_id INTEGER,
                exam_id TEXT,
                parameters TEXT,
                worker_id TEXT,
                heartbeat_at TIMESTAMP,
                started_at TIMESTAMP,
                completed_at TIMESTAMP,
                error_message TEXT,
                created_at TIMESTAMP DEFAULT (datetime('now', '+8 hours')),
                updated_at TIMESTAMP DEFAULT (datetime('now', '+8 hours'))
            );
            """
        )

        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_tasks_status_type
            ON tasks (status, task_type);
            """
        )

        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_tasks_heartbeat
            ON tasks (heartbeat_at) WHERE status = 'running';
            """
        )

        self.conn.commit()
        logger.debug("表结构检查完成 (CREATE TABLE IF NOT EXISTS)。")

    def _set_update_triggers(self, cursor: sqlite3.Cursor):
        """为需要自动更新 updated_at 时间戳的表创建触发器。"""
        # users 表的触发器
        cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS update_users_updated_at
        AFTER UPDATE ON users
        FOR EACH ROW
        BEGIN
            UPDATE users SET updated_at = (datetime('now', '+8 hours')) WHERE id = OLD.id;
        END;
        """)
        
        # results 表的触发器
        cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS update_results_updated_at
        AFTER UPDATE ON results
        FOR EACH ROW
        BEGIN
            UPDATE results SET updated_at = (datetime('now', '+8 hours')) WHERE id = OLD.id;
        END;
        """)

        # tasks 表的触发器
        cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS update_tasks_updated_at
        AFTER UPDATE ON tasks
        FOR EACH ROW
        BEGIN
            UPDATE tasks SET updated_at = (datetime('now', '+8 hours')) WHERE task_id = OLD.task_id;
        END;
        """)
        logger.info("数据库 `updated_at` 触发器已设置。")

    def _check_and_migrate_database(self, cursor) -> None:
        """检查并执行数据库迁移（仅用于从旧版本升级）。"""
        
        # 迁移1: 为 students 表添加 total_score 字段
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='students';")
        if cursor.fetchone(): # 仅在 students 表存在时检查
            cursor.execute("PRAGMA table_info(students)")
            columns = [row[1] for row in cursor.fetchall()]
            if 'total_score' not in columns:
                logger.info("正在迁移数据库：为students表添加total_score字段...")
                cursor.execute("ALTER TABLE students ADD COLUMN total_score REAL DEFAULT 0")
                self.conn.commit()
                logger.info("数据库迁移完成: students.total_score 已添加")

        # 迁移2: 修复 results 表的错误外键
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='results';")
        if not cursor.fetchone(): # results 表不存在，无需迁移
            return

        # 检查是否存在指向 questions(id) 的错误外键
        cursor.execute("PRAGMA foreign_key_list(results)")
        # fk_info[2] is target table, fk_info[3] is 'from' column
        has_bad_fk = any(fk[2] == 'questions' and fk[3] == 'question_id' for fk in cursor.fetchall())

        # 只有当检测到错误的外键时，才执行修复
        if has_bad_fk:
            logger.info("检测到旧的 results 表外键结构，准备修复...")
            
            # 为安全起见，只对空表操作
            cursor.execute("SELECT COUNT(*) FROM results")
            if cursor.fetchone()[0] > 0:
                logger.error("无法自动修复！results 表中已有数据。请手动备份并重建数据库。")
                return

            logger.info("正在修复results表外键结构（空表重建）...")
            cursor.execute("DROP TABLE results;")
            # 直接使用正确的DDL重建表
            cursor.execute(
                """
                CREATE TABLE results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    exam_id TEXT NOT NULL,
                    student_id INTEGER NOT NULL,
                    question_id INTEGER NOT NULL,
                    recognized_text TEXT,
                    score REAL,
                    grader_comment TEXT,
                    created_by INTEGER,
                    updated_by INTEGER,
                    created_at TIMESTAMP DEFAULT (datetime('now', '+8 hours')),
                    updated_at TIMESTAMP DEFAULT (datetime('now', '+8 hours')),
                    UNIQUE (exam_id, student_id, question_id),
                    FOREIGN KEY (exam_id) REFERENCES exams (exam_id) ON DELETE CASCADE,
                    FOREIGN KEY (student_id) REFERENCES students (id) ON DELETE CASCADE,
                    FOREIGN KEY (created_by) REFERENCES users (id),
                    FOREIGN KEY (updated_by) REFERENCES users (id)
                );
                """
            )
            self.conn.commit()
            logger.info("results表外键结构修复完成。")

        # 迁移3: 为 results 表添加审计字段
        cursor.execute("PRAGMA table_info(results)")
        columns = [row[1] for row in cursor.fetchall()]
        missing_columns = []
        
        if 'created_by' not in columns:
            missing_columns.append(('created_by', 'INTEGER'))
        if 'updated_by' not in columns:
            missing_columns.append(('updated_by', 'INTEGER'))
        if 'created_at' not in columns:
            missing_columns.append(('created_at', 'TIMESTAMP DEFAULT (datetime(''now'', ''+8 hours''))'))
        if 'updated_at' not in columns:
            missing_columns.append(('updated_at', 'TIMESTAMP DEFAULT (datetime(''now'', ''+8 hours''))'))
        
        if missing_columns:
            logger.info("正在迁移数据库：为results表添加审计字段...")
            for col_name, col_type in missing_columns:
                try:
                    cursor.execute(f"ALTER TABLE results ADD COLUMN {col_name} {col_type}")
                    logger.info(f"已添加列: results.{col_name}")
                except Exception as e:
                    logger.error(f"添加列 {col_name} 失败: {e}")
            
            self.conn.commit()
            logger.info("数据库迁移完成: results表审计字段已添加")

        # 新增迁移4: 为 manual_students 表添加 mh 字段（密号扩展）
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='manual_students';")
        if cursor.fetchone():
            cursor.execute("PRAGMA table_info(manual_students)")
            ms_columns = [row[1] for row in cursor.fetchall()]
            if 'mh' not in ms_columns:
                try:
                    logger.info("正在迁移数据库：为 manual_students 表添加 mh 字段...")
                    cursor.execute("ALTER TABLE manual_students ADD COLUMN mh TEXT")
                    self.conn.commit()
                    logger.info("数据库迁移完成: manual_students.mh 已添加")
                except Exception as e:
                    logger.error(f"添加 manual_students.mh 失败: {e}")
            # 添加 mh_int 整数列，用于数值排序
            if 'mh_int' not in ms_columns:
                try:
                    logger.info("正在迁移数据库：为 manual_students 表添加 mh_int 字段...")
                    cursor.execute("ALTER TABLE manual_students ADD COLUMN mh_int INTEGER")
                    self.conn.commit()
                    logger.info("数据库迁移完成: manual_students.mh_int 已添加")
                except Exception as e:
                    logger.error(f"添加 manual_students.mh_int 失败: {e}")
            # 回填 mh_int：仅对纯数字的 mh 文本进行转换
            try:
                # 仅在实际有数据更新时打印日志，避免噪声
                affected = cursor.execute(
                    """
                    UPDATE manual_students
                    SET mh_int = CAST(mh AS INTEGER)
                    WHERE mh_int IS NULL AND mh IS NOT NULL AND mh <> '' AND mh GLOB '[0-9]*'
                    """
                ).rowcount
                self.conn.commit()
                if affected and affected > 0:
                    logger.info(f"已根据 mh 回填 mh_int（仅数字值），受影响行数: {affected}")
            except Exception as e:
                logger.error(f"mh_int 回填失败: {e}")

        # 迁移5: 为 tasks 表添加 worker_id, heartbeat_at, started_at, completed_at, error_message 字段
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='tasks';")
        if cursor.fetchone():
            cursor.execute("PRAGMA table_info(tasks)")
            task_columns = [row[1] for row in cursor.fetchall()]
            task_missing = []
            if 'worker_id' not in task_columns:
                task_missing.append(('worker_id', 'TEXT'))
            if 'heartbeat_at' not in task_columns:
                task_missing.append(('heartbeat_at', 'TIMESTAMP'))
            if 'started_at' not in task_columns:
                task_missing.append(('started_at', 'TIMESTAMP'))
            if 'completed_at' not in task_columns:
                task_missing.append(('completed_at', 'TIMESTAMP'))
            if 'error_message' not in task_columns:
                task_missing.append(('error_message', 'TEXT'))
            if task_missing:
                logger.info("正在迁移数据库：为tasks表添加僵尸任务检测字段...")
                for col_name, col_type in task_missing:
                    try:
                        cursor.execute(f"ALTER TABLE tasks ADD COLUMN {col_name} {col_type}")
                        logger.info(f"已添加列: tasks.{col_name}")
                    except Exception as e:
                        logger.error(f"添加列 {col_name} 失败: {e}")
                self.conn.commit()
                logger.info("数据库迁移完成: tasks表僵尸任务检测字段已添加")

    # ---------------------------------------------------------
    #               试卷与题目相关操作
    # ---------------------------------------------------------
    def insert_exam_from_json(self, json_path: Path | str, img_root_path: Optional[str] = None) -> None:
        """从 JSON 文件读取试卷与题目信息并写入数据库。

        Args:
            json_path: 包含试卷信息（格式见 ``data/2024.json``）的文件路径。
            img_root_path: 图片根目录，可选。若提供将写入 exams.img_root_path。
        """
        json_path = Path(json_path)
        if not json_path.is_file():
            logger.error(f"未找到试卷 JSON 文件: {json_path}")
            return

        with json_path.open("r", encoding="utf-8") as fp:
            paper_data = json.load(fp)

        exam_id: str = paper_data["id"]
        logger.info(f"正在写入试卷 {exam_id} 数据……")

        # 写入 exam
        self.conn.execute(
            """
            INSERT OR IGNORE INTO exams (exam_id, name, description, total_score, img_root_path)
            VALUES (?, ?, ?, ?, ?);
            """,
            (
                exam_id,
                paper_data.get("name"),
                paper_data.get("description"),
                paper_data.get("total_score"),
                img_root_path,
            ),
        )

        # 写入 questions
        questions: List[Dict[str, Any]] = paper_data.get("questions", [])
        question_records: List[Tuple] = []
        for q in questions:
            record: Tuple = (
                exam_id,
                q.get("id"),
                q.get("content"),
                q.get("standard_answer"),
                q.get("score"),
                q.get("question_type"),
                q.get("num_blanks"),
                q.get("explanation"),
                json.dumps(q.get("crop_coordinates", {}), ensure_ascii=False),
            )
            question_records.append(record)

        self.conn.executemany(
            """
            INSERT INTO questions (
                exam_id, question_id, content, standard_answer, score,
                question_type, num_blanks, explanation, crop_coordinates
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            question_records,
        )

        self.conn.commit()
        logger.info(f"试卷 {exam_id} 及其题目写入完成，共 {len(question_records)} 题")

    # ---------------------------------------------------------
    #               新增：直接写入 ExamPaper 对象
    # ---------------------------------------------------------
    def insert_exam_paper(self, exam_paper: "ExamPaper", img_root_path: Optional[str] = None) -> None:
        """
        向数据库中插入（或更新）一个完整的 ExamPaper 对象。
        
        Args:
            exam_paper: 包含所有试卷和题目信息的 ExamPaper 对象。
            img_root_path: 图片根目录，可选。
        """
        logger.info(f"正在向数据库写入试卷 '{exam_paper.id}'...")
        
        # 使用事务确保操作的原子性
        with self.conn:
            # 1. 插入或更新 exam 记录
            self.conn.execute(
                """
                INSERT INTO exams (exam_id, name, description, total_score, img_root_path)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(exam_id) DO UPDATE SET
                    name=excluded.name,
                    description=excluded.description,
                    total_score=excluded.total_score,
                    img_root_path=excluded.img_root_path;
                """,
                (
                    exam_paper.id,
                    exam_paper.name,
                    getattr(exam_paper, "description", None),
                    exam_paper.total_score,
                    img_root_path,
                ),
            )

            # 2. 先删除该试卷已有的所有题目，为覆盖更新做准备
            self.conn.execute("DELETE FROM questions WHERE exam_id = ?", (exam_paper.id,))
            
            # 3. 插入新的题目列表
            self.insert_exam_paper_questions(exam_paper)

        logger.info(f"试卷 '{exam_paper.id}' 已成功保存。")
        
    def insert_exam_paper_questions(self, exam_paper: "ExamPaper") -> None:
        """仅将 ExamPaper 对象中的题目列表插入数据库。"""
        
        questions_to_insert = []
        for q in exam_paper.questions:
            questions_to_insert.append((
                exam_paper.id,
                q.id,
                q.content,
                q.standard_answer,
                q.score,
                q.question_type,
                q.num_blanks,
                q.explanation,
                json.dumps(q.crop_coordinates if q.crop_coordinates else {}, ensure_ascii=False)
            ))

        if questions_to_insert:
            self.conn.executemany(
                """
                INSERT INTO questions (exam_id, question_id, content, standard_answer, score, question_type, num_blanks, explanation, crop_coordinates)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                questions_to_insert
            )
            self.conn.commit()
            logger.info(f"成功为试卷 '{exam_paper.id}' 插入 {len(questions_to_insert)} 条题目记录。")

    # ---------------------------------------------------------
    #               通用资源释放
    # ---------------------------------------------------------
    def close(self) -> None:
        """关闭数据库连接。"""
        if self.conn:
            self.conn.close()
            logger.debug("数据库连接已关闭。")

    # ---------------------------------------------------------
    #               查询相关操作
    # ---------------------------------------------------------
    def list_exam_papers(self) -> Dict[str, "ExamPaper"]:
        """列出数据库中所有的试卷模板。

        Returns:
            一个字典，键为试卷ID，值为 ExamPaper 对象。
        """
        from .question_repo import list_questions_by_exam  # 局部导入避免循环依赖
        
        cursor = self.conn.cursor()
        cursor.execute("SELECT exam_id, name, description, total_score, img_root_path FROM exams;")
        rows = cursor.fetchall()
        
        papers = {}
        for row in rows:
            exam_id, name, desc, total_score, img_root_path = row
            questions = list_questions_by_exam(exam_id)
            papers[exam_id] = ExamPaper(
                id=exam_id,
                name=name,
                description=desc,
                total_score=total_score,
                questions=questions,
                img_root_path=img_root_path,
            )
        return papers