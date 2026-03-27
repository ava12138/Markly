"""
core.db 包
提供一个统一的、高层次的数据库访问接口。

该包的目的是将应用程序的其余部分（尤其是UI和页面逻辑）与底层的数据库实现完全隔离。
所有数据库操作都应通过此处导出的函数进行。

设计原则:
1.  **统一入口**: 所有 repo 模块的功能都通过 `core.db` 统一导出。
2.  **依赖隔离**: `pages` 或 `ui` 层的代码应该只 `import core.db`，绝不能直接导入
    `core.db.manager` 或任何特定的 `repo` 文件。
3.  **清晰命名**: 函数名清晰地描述其业务功能 (e.g., `save_exam_paper`, `list_students`)。
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# --- 加载环境变量 (.env) 并统一数据库文件路径配置 ---
# 优先加载项目根目录的 .env，确保 EXAM_DB_PATH 等配置生效
project_root = Path(__file__).parent.parent
load_dotenv(project_root / ".env")

# 默认为 /data/lzx/db/exam_data.db，可以通过环境变量覆盖
DB_PATH_STR = os.environ.get("EXAM_DB_PATH", "/data/lzx/db/exam_data.db")
DB_PATH = Path(DB_PATH_STR)


# --- 从各个 repo 模块导入功能 ---
# 这样，调用方只需 `from core.db import ...`
from .manager import DatabaseManager

from .exam_repo import (
    save_exam_paper,
    get_exam_paper,
    list_exam_papers,
    exam_exists,
    update_question_answer,
    batch_update_question_answers,
)
from .image_repo import (
    list_images_by_exam,
    list_images_by_student,
    get_student_question_image,
    insert_image_record,
    scan_and_insert_images,
    get_unrecognized_images,
    get_unrecognized_count,
    get_student_original_image,
    batch_get_student_question_image,
)
from .result_repo import (
    upsert_ocr_result,
    upsert_grade_result,
    get_average_score_for_question,
    get_result,
    get_results_by_student,
    get_results_by_student_ids,
    get_results_by_question,
    get_student_completion_status,
    get_ungraded_results,
    get_ungraded_count,
    get_results_with_user_info,
    get_manual_score_for_student_question,
    get_results_by_compatison,
)
from .student_repo import (
    create_student_if_not_exists,
    list_students,
    get_student_by_secret_code,
    get_student_by_id,
    update_student_total_score,
    get_student_total_score,
    count_students_per_exam,
    get_average_total_score_for_exam,
    calculate_and_update_student_total_score,
    batch_update_students_total_score,
)
from .misc_repo import (
    initialize_database,
    clear_exam_data,
    get_database_stats,
    deduplicate_images_for_exam,
    clear_mismatched_question_results,
    clear_mismatched_results_with_filters,
    reset_table,
    clear_exam_results,
    clear_results_by_question_and_score,
    export_exam_scores_to_csv,
    export_total_score_diff_to_txt,
)
from .question_repo import (
    list_questions_by_exam,
    delete_questions_by_exam,
)
from .user_repo import (
    create_user,
    get_user_by_username,
    get_user_by_id,
    list_users,
    update_user,
    delete_user,
    verify_password,
    hash_password,
)
from .auth_repo import (
    authenticate_user,
    create_session,
    get_session,
    delete_session,
    cleanup_expired_sessions,
    get_user_by_session,
)
from .grading_history_repo import (
    record_grading_operation,
    get_grading_history,
    get_user_grading_history,
    get_question_grading_history,
)
from .stats_repo import (
    get_system_overview_stats,
    get_exam_detailed_stats,
    get_grading_completion_stats,
    get_ocr_completion_stats,
    get_grading_status_stats,
    get_students_by_score_range,
    get_item_score_pairs,
    get_quality_comparison_data_fast,
    get_quality_comparison_global_stats,
    get_quality_comparison_export_rows,
)
from .task_repo import (
    create_task_record,
    update_task_progress,
    set_task_failed,
    cancel_task_record,
    get_task_record,
    update_task_priority,
    list_tasks as list_task_records,
    claim_task,
    update_heartbeat,
    complete_task,
    get_stale_tasks,
    reset_task_to_pending,
    get_task_payload,
)
from .solution_space_repo import (
    get_solution_space,
    has_solution_space,
    save_solution_space,
    delete_solution_space,
)

# --- 统一导出所有公共 API ---
__all__ = [
    # --- 全局配置 ---
    "DB_PATH",
    "DatabaseManager",
    # --- 考试管理 (exam_repo) ---
    "save_exam_paper",
    "get_exam_paper",
    "list_exam_papers",
    "exam_exists",
    "update_question_answer",
    "batch_update_question_answers",
    # --- 问题管理 (question_repo) ---
    "list_questions_by_exam",
    "delete_questions_by_exam",
    # --- 学生管理 (student_repo) ---
    "create_student_if_not_exists",
    "list_students",
    "get_student_by_secret_code",
    "get_student_by_id",
    "update_student_total_score",
    "get_student_total_score",
    "count_students_per_exam",
    "get_average_total_score_for_exam",
    "calculate_and_update_student_total_score", 
    "batch_update_students_total_score",
    # --- 图片管理 (image_repo) ---
    "list_images_by_exam",
    "list_images_by_student",
    "get_student_question_image",
    "insert_image_record",
    "scan_and_insert_images",
    "get_unrecognized_images",
    "get_unrecognized_count",
    "get_student_original_image",
    "batch_get_student_question_image",
    # --- 结果管理 (result_repo) ---
    "upsert_ocr_result",
    "upsert_grade_result",
    "get_average_score_for_question",
    "get_result",
    "get_results_by_student",
    "get_results_by_student_ids",
    "get_results_by_question",
    "get_student_completion_status",
    "get_ungraded_results",
    "get_ungraded_count",
    "get_results_with_user_info",
    "get_manual_score_for_student_question",
    "get_results_by_compatison",
    # --- 用户管理 (user_repo) ---
    "create_user",
    "get_user_by_username",
    "get_user_by_id",
    "list_users",
    "update_user",
    "delete_user",
    "verify_password",
    "hash_password",
    # --- auth 管理 (auth_repo) ---
    "authenticate_user",
    "create_session",
    "get_session",
    "delete_session",
    "cleanup_expired_sessions",
    "get_user_by_session",
    # --- 历史记录 (grading_history_repo) ---
    "record_grading_operation",
    "get_grading_history",
    "get_user_grading_history",
    "get_question_grading_history",
    # --- 统计信息 (stats_repo) ---
    "get_system_overview_stats",
    "get_exam_detailed_stats",
    "get_grading_completion_stats",
    "get_ocr_completion_stats",
    "get_grading_status_stats",
    "get_students_by_score_range",
    "get_item_score_pairs",
    "get_quality_comparison_global_stats",
    "get_quality_comparison_data_fast",
    "get_quality_comparison_export_rows",
    # --- 其他/通用 (misc_repo) ---
    "initialize_database",
    "clear_exam_data",
    "get_database_stats",
    "deduplicate_images_for_exam",
    "clear_mismatched_question_results",
    "clear_mismatched_results_with_filters",
    "reset_table",
    "clear_exam_results",
    "clear_results_by_question_and_score",
    "export_exam_scores_to_csv",
    "export_total_score_diff_to_txt",
    # --- 任务管理 (task_repo) ---
    "create_task_record",
    "update_task_progress",
    "set_task_failed",
    "cancel_task_record",
    "get_task_record",
    "update_task_priority",
    "list_task_records",
    "claim_task",
    "update_heartbeat",
    "complete_task",
    "get_stale_tasks",
    "reset_task_to_pending",
    "get_task_payload",
    # --- 解题空间管理 (solution_space_repo) ---
    "get_solution_space",
    "has_solution_space",
    "save_solution_space",
    "delete_solution_space",
]