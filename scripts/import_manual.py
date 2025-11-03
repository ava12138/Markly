import os
import sqlite3
from pathlib import Path
from dbfread import DBF

# 统一 DB 路径来源：从 db 模块导入 DB_PATH，并加载项目根 .env
project_root = Path(__file__).parent.parent
import sys
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
from db import DB_PATH

# 数据目录默认在项目根 data/，可通过环境变量 MANUAL_DATA_DIR 覆盖
DATA_DIR = os.environ.get("MANUAL_DATA_DIR", str(project_root / "data"))

def parse_absent(qk):
    """缺考标记转换为0/1"""
    try:
        return int(qk)
    except Exception:
        return 0


def ensure_mh_column(conn: sqlite3.Connection):
    """确保 manual_students 表存在 mh 列。若不存在则添加。
    在不破坏现有结构的前提下执行 ALTER TABLE。
    """
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(manual_students)")
    cols = [row[1] for row in cur.fetchall()]
    if 'mh' not in cols:
        try:
            cur.execute("ALTER TABLE manual_students ADD COLUMN mh TEXT")
            conn.commit()
        except Exception:
            # 可能并发或权限导致失败，忽略以提升健壮性
            pass
    # 同时确保存在数值版 mh_int，便于数值排序
    if 'mh_int' not in cols:
        try:
            cur.execute("ALTER TABLE manual_students ADD COLUMN mh_int INTEGER")
            conn.commit()
        except Exception:
            pass


def import_dbf(dbf_path, exam_id, conn):
    cursor = conn.cursor()
    # 先清理旧数据
    cursor.execute("DELETE FROM manual_students WHERE exam_id = ?", (exam_id,))
    cursor.execute("DELETE FROM manual_scores WHERE exam_id = ?", (exam_id,))
    conn.commit()

    # 确保 mh 列存在
    ensure_mh_column(conn)

    table = DBF(dbf_path, encoding='gbk')
    for row in table:
        secret_code = str(row['ksh']).strip()
        total_score = float(row['zgtzf']) if row['zgtzf'] not in (None, '', ' ') else None
        absent = parse_absent(row.get('qk', 0))
        mh = None
        # 支持 mh 字段（若 DBF 或数据源提供）
        if 'mh' in row and row['mh'] not in (None, '', ' '):
            mh = str(row['mh']).strip()
        # 数值版 mh
        mh_int = None
        if mh not in (None, ''):
            try:
                mh_int = int(mh)
            except Exception:
                mh_int = None

        # 插入manual_students（包含 mh 与 mh_int）
        cursor.execute(
            "INSERT OR REPLACE INTO manual_students (exam_id, secret_code, total_score, absent, mh, mh_int) VALUES (?, ?, ?, ?, ?, ?)",
            (exam_id, secret_code, total_score, absent, mh, mh_int)
        )

        # 插入manual_scores
        for col, value in row.items():
            if col in ('ksh', 'mh', 'zgtzf', 'qk'):
                continue
            if value in (None, '', ' '):
                continue
            score = float(value)
            # 题号和类型解析
            if col.startswith('T') and '-' in col:
                # 图片总分，如T13-15
                question_id = col[1:]  # 去掉T
                score_type = 'image_sum'
            elif col.startswith('T'):
                # 图片总分，如T21
                question_id = col[1:]
                score_type = 'image_sum'
            elif col.startswith('t'):
                # 单题分，如t13_1、t21_2
                question_id = col[1:]
                score_type = 'single'
            else:
                continue  # 跳过未知列
            cursor.execute(
                "INSERT OR REPLACE INTO manual_scores (exam_id, secret_code, question_id, score, score_type, raw_col) VALUES (?, ?, ?, ?, ?, ?)",
                (exam_id, secret_code, question_id, score, score_type, col)
            )
    conn.commit()


def main():
    # 确保数据目录存在
    data_dir = Path(DATA_DIR)
    if not data_dir.exists():
        print(f"数据目录不存在: {data_dir}")
        return

    conn = sqlite3.connect(str(DB_PATH))
    try:
        for fname in os.listdir(data_dir):
            if fname.lower().endswith('.dbf'):
                exam_id = os.path.splitext(fname)[0]
                dbf_path = data_dir / fname
                print(f"正在导入 {dbf_path} (exam_id={exam_id}) ...")
                import_dbf(str(dbf_path), exam_id, conn)
        print("导入完成。")
    finally:
        conn.close()

if __name__ == "__main__":
    main()