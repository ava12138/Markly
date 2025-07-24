import os
import sqlite3
from dbfread import DBF

DB_PATH = "/data/lzx/db/exam_data.db"
DATA_DIR = "/home/lzx/lib/xm/data/"

def parse_absent(qk):
    """缺考标记转换为0/1"""
    try:
        return int(qk)
    except Exception:
        return 0

def import_dbf(dbf_path, exam_id, conn):
    cursor = conn.cursor()
    # 先清理旧数据
    cursor.execute("DELETE FROM manual_students WHERE exam_id = ?", (exam_id,))
    cursor.execute("DELETE FROM manual_scores WHERE exam_id = ?", (exam_id,))
    conn.commit()
    
    table = DBF(dbf_path, encoding='gbk')
    for row in table:
        secret_code = str(row['ksh']).strip()
        total_score = float(row['zgtzf']) if row['zgtzf'] not in (None, '', ' ') else None
        absent = parse_absent(row.get('qk', 0))

        # 插入manual_students
        cursor.execute(
            "INSERT OR REPLACE INTO manual_students (exam_id, secret_code, total_score, absent) VALUES (?, ?, ?, ?)",
            (exam_id, secret_code, total_score, absent)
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
    conn = sqlite3.connect(DB_PATH)
    for fname in os.listdir(DATA_DIR):
        if fname.lower().endswith('.dbf'):
            exam_id = os.path.splitext(fname)[0]
            dbf_path = os.path.join(DATA_DIR, fname)
            print(f"正在导入 {dbf_path} (exam_id={exam_id}) ...")
            import_dbf(dbf_path, exam_id, conn)
    conn.close()
    print("导入完成。")

if __name__ == "__main__":
    main()