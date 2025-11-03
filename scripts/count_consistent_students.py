"""
统计满足以下条件的学生人数：
1) 题号 13、14、15 的人工分与 AI 分完全一致（相等）
2) 主观题 16、17、18 的人工分与 AI 分的分差都在 3 分以内（含 3）

数据来源：
- AI 分：results.score（按 exam_id + student_id + question_id 唯一）
- 人工分：manual_scores（按 exam_id + secret_code 聚合，score_type='single' 的小题分按题号前缀聚合到基题号）

用法示例：
    python scripts/count_consistent_students.py --exam_id Z13GS2

仅输出一个整数人数。
"""

from __future__ import annotations

import argparse
import logging
from typing import Optional

import sys
import os
from pathlib import Path

# 添加项目根目录到 Python 路径，保证能导入 db 包
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from db.manager import DatabaseManager
from db import DB_PATH

logger = logging.getLogger(__name__)


def count_students(exam_id: str, db_path: Optional[str] = None) -> int:
    """统计满足条件的学生人数。

    条件：
    - 13、14、15 三题人工分与 AI 分完全一致（manual_score == ai_score）
    - 16、17、18 三题分差绝对值 <= 3

    Args:
        exam_id: 试卷ID
        db_path: 数据库路径（可选，默认使用系统配置的 DB_PATH）

    Returns:
        人数（int）
    """
    db = DatabaseManager(db_path or DB_PATH)
    try:
        # 复用 stats_repo 的逐题聚合思路：
        # - 从 manual_scores 聚合出 base_question_id 的人工分（score_type='single'）
        # - 与 results + students 的 secret_code 对齐
        # - 只关注题号 13..18，并要求 r.score 非空
        sql = f"""
        WITH ms_agg AS (
            SELECT 
                exam_id,
                secret_code,
                CAST(SUBSTR(question_id, 1, INSTR(question_id || '.', '.') - 1) AS INTEGER) AS base_question_id,
                SUM(score) AS manual_score
            FROM manual_scores 
            WHERE exam_id = ? AND score_type = 'single'
            GROUP BY exam_id, secret_code, base_question_id
        ),
        item_data AS (
            SELECT 
                r.exam_id,
                s.secret_code,
                r.question_id,
                ms_agg.manual_score AS manual_score,
                r.score AS ai_score
            FROM results r
            LEFT JOIN students s ON r.exam_id = s.exam_id AND r.student_id = s.id
            LEFT JOIN ms_agg 
                ON r.exam_id = ms_agg.exam_id 
               AND s.secret_code = ms_agg.secret_code 
               AND r.question_id = ms_agg.base_question_id
            WHERE r.exam_id = ?
              AND r.question_id IN (13,14,15,16,17,18)
              AND r.score IS NOT NULL
              AND s.total_score IS NOT NULL AND s.total_score != 0
        )
        SELECT COUNT(*) FROM (
            SELECT secret_code
            FROM item_data
            GROUP BY exam_id, secret_code
            HAVING 
                -- 13-15：必须都有人为与AI分存在
                SUM(CASE WHEN question_id IN (13,14,15) AND manual_score IS NOT NULL AND ai_score IS NOT NULL THEN 1 ELSE 0 END) = 3
                AND
                -- 13-15：完全一致
                SUM(CASE WHEN question_id IN (13,14,15) AND manual_score = ai_score THEN 1 ELSE 0 END) = 3
                AND
                -- 16-18：必须都有人为与AI分存在
                SUM(CASE WHEN question_id IN (16,17,18) AND manual_score IS NOT NULL AND ai_score IS NOT NULL THEN 1 ELSE 0 END) = 3
                AND
                -- 16-18：分差<=3
                SUM(CASE WHEN question_id IN (16,17,18) AND ABS(manual_score - ai_score) <= 3 THEN 1 ELSE 0 END) = 3
        ) x
        """

        params = [exam_id, exam_id]
        row = db.conn.execute(sql, params).fetchone()
        count = int(row[0]) if row and row[0] is not None else 0
        logger.info(f"考试 {exam_id} 满足条件的学生人数：{count}")
        return count
    except Exception as e:
        logger.error(f"统计失败：{e}", exc_info=True)
        raise
    finally:
        db.close()


def count_union_nonzero_total_scores(exam_id: str, db_path: Optional[str] = None) -> int:
    """统计并集人数：manual_students.total_score != 0 或 students.total_score != 0 的去重并集人数。

    Args:
        exam_id: 试卷ID
        db_path: 数据库路径（可选）

    Returns:
        人数（int）
    """
    db = DatabaseManager(db_path or DB_PATH)
    try:
        sql = """
        SELECT COUNT(DISTINCT secret_code) FROM (
            SELECT secret_code 
            FROM manual_students 
            WHERE exam_id = ? AND total_score IS NOT NULL AND total_score != 0
            UNION
            SELECT secret_code 
            FROM students 
            WHERE exam_id = ? AND total_score IS NOT NULL AND total_score != 0
        ) u
        """
        row = db.conn.execute(sql, (exam_id, exam_id)).fetchone()
        count = int(row[0]) if row and row[0] is not None else 0
        logger.info(f"考试 {exam_id} 并集人数（manual_students 或 students 总分非零）：{count}")
        return count
    except Exception as e:
        logger.error(f"统计并集失败：{e}", exc_info=True)
        raise
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "统计 13-15 题分数一致且 16-18 题分差<=3 的学生人数（按 exam_id）。"
        )
    )
    parser.add_argument("--exam-id", required=True, help="试卷ID，例如 Z13GS2")
    parser.add_argument("--union-only", action="store_true", help="只输出并集人数：manual_students 或 students 总分非零的并集")
    args = parser.parse_args()

    if args.union_only:
        union_count = count_union_nonzero_total_scores(args.exam_id)
        print(union_count)
    else:
        result = count_students(args.exam_id)
        print(result)


if __name__ == "__main__":
    main()