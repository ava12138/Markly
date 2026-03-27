"""
Grader Worker
从Redis队列消费评分批量任务，执行评分逻辑（支持LangGraph多智能体编排）

职责：
1. 从Redis队列dequeue任务
2. 从数据库查询待评分的数据
3. 执行评分
4. 定期更新心跳
5. 任务完成后更新SQLite + 清除Redis缓存
"""
import logging
import os
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
load_dotenv(project_root / ".env")

import uuid

from core.task_manager import task_manager, TaskStatus, TaskType
from core.graders import perform_grade
from db import upsert_grade_result, get_ungraded_results, get_exam_paper, batch_update_students_total_score
from schemas import GradeResult, Question

logger = logging.getLogger(__name__)


class GraderWorker:
    """
    Grader Worker - 独立进程，从Redis消费评分任务
    """

    def __init__(
        self,
        worker_id: Optional[str] = None,
        gpu_id: Optional[int] = None,
        poll_interval: float = 1.0,
        heartbeat_interval: int = 10,
    ):
        self.worker_id = worker_id or f"grade_worker_{uuid.uuid4().hex[:6]}"
        self.gpu_id = gpu_id
        self.poll_interval = poll_interval
        self.heartbeat_interval = heartbeat_interval

        self._running = False
        self._stop_event = threading.Event()

        if gpu_id is not None:
            os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu_id)
            logger.info(f"Worker {self.worker_id} 设置 GPU {gpu_id}")

        logger.info(f"Grader Worker {self.worker_id} 初始化完成")

    def _setup_signal_handlers(self):
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def _signal_handler(self, signum, frame):
        logger.info(f"Worker {self.worker_id} 收到信号 {signum}，准备停止...")
        self._running = False
        self._stop_event.set()

    def _heartbeat_loop(self, task_id: str):
        """心跳更新线程"""
        while self._running and not self._stop_event.is_set():
            time.sleep(self.heartbeat_interval)
            try:
                task_manager.heartbeat(task_id)
            except Exception as e:
                logger.warning(f"心跳更新失败: {e}")

    def _grade_batch_items(
        self,
        batch: List[Dict[str, Any]],
        question_map: Dict[int, Question],
        mode: str,
        user_id: Optional[int],
        task_id: Optional[str] = None,
    ) -> tuple[List[GradeResult], int, int]:
        """
        对一批数据进行评分

        Args:
            batch: 待评分数据列表
            question_map: 题目ID到题目对象的映射
            mode: 评分模式
            user_id: 用户ID
            task_id: 任务ID（用于取消检查）

        Returns:
            (grade_results, success_count, failed_count)
        """
        questions = []
        answers = []
        valid_items = []

        for item in batch:
            qobj = question_map.get(item["question_id"])
            if not qobj:
                continue
            questions.append(qobj)
            answers.append(item.get("recognized_text", ""))
            valid_items.append(item)

        if not questions:
            return [], 0, len(batch)

        try:
            grade_results = perform_grade(
                questions, answers, mode, use_concurrent=True, task_id=task_id
            )

            for i, gr in enumerate(grade_results):
                if i < len(valid_items):
                    bitem = valid_items[i]
                    result = GradeResult(
                        exam_id=bitem["exam_id"],
                        student_id=bitem["student_id"],
                        question_id=bitem["question_id"],
                        score=gr.score,
                        grader_comment=gr.grader_comment,
                    )
                    upsert_grade_result(result, user_id=user_id)

            success_count = len(grade_results)
            failed_count = len(batch) - len(valid_items) + (len(valid_items) - len(grade_results))
            return grade_results, success_count, failed_count

        except Exception as e:
            logger.error(f"评分失败: {e}")
            return [], 0, len(batch)

    def process_task(self, task_id: str, payload: Dict[str, Any]) -> bool:
        """
        处理单个评分任务

        Args:
            task_id: 任务ID
            payload: 任务数据（只含元数据）

        Returns:
            True if success
        """
        exam_id = payload.get("exam_id")
        user_id = payload.get("user_id")
        parameters = payload.get("parameters", {})
        mode = parameters.get("mode", "local")
        batch_size = parameters.get("batch_size", 20)
        question_id = parameters.get("question_id")

        if not exam_id:
            logger.error(f"任务 {task_id} 缺少 exam_id")
            task_manager.finish_task(task_id, error_message="缺少exam_id", success=False)
            return False

        paper = get_exam_paper(exam_id)
        if not paper:
            logger.error(f"试卷 {exam_id} 不存在")
            task_manager.finish_task(task_id, error_message=f"试卷 {exam_id} 不存在", success=False)
            return False

        question_map = {q.id: q for q in paper.questions}

        ungraded_data = get_ungraded_results(exam_id, question_id)

        if not ungraded_data:
            logger.warning(f"任务 {task_id} 没有未评分数据")
            task_manager.finish_task(task_id, success=True)
            return True

        total_items = len(ungraded_data)
        logger.info(f"开始处理评分任务 {task_id}, 共 {total_items} 条")

        success_count = 0
        failed_count = 0

        heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop,
            args=(task_id,),
            daemon=True,
        )
        heartbeat_thread.start()

        try:
            batch = []
            for item in ungraded_data:
                if not self._running:
                    logger.warning(f"Worker {self.worker_id} 被强制停止，任务 {task_id} 未完成")
                    return False

                batch.append(item)

                if len(batch) == batch_size:
                    grade_results, batch_success, batch_failed = self._grade_batch_items(
                        batch, question_map, mode, user_id, task_id
                    )

                    success_count += batch_success
                    failed_count += batch_failed

                    task_manager.update_progress(
                        task_id, len(batch), batch_success, batch_failed
                    )
                    logger.info(
                        f"评分进度: 成功 {success_count}, 失败 {failed_count}"
                    )
                    batch = []

            if batch:
                grade_results, batch_success, batch_failed = self._grade_batch_items(
                    batch, question_map, mode, user_id, task_id
                )
                success_count += batch_success
                failed_count += batch_failed
                task_manager.update_progress(
                    task_id, len(batch), batch_success, batch_failed
                )

            batch_update_students_total_score(exam_id)

            task_manager.finish_task(task_id, success=True)
            logger.info(
                f"任务 {task_id} 完成: 成功 {success_count}, 失败 {failed_count}"
            )
            return True

        except Exception as e:
            error_msg = f"评分任务 {task_id} 执行失败: {e}"
            logger.error(error_msg)
            task_manager.finish_task(task_id, error_message=error_msg, success=False)
            return False

    def run(self):
        """主循环：持续从Redis队列消费任务"""
        self._running = True
        self._setup_signal_handlers()

        logger.info(f"Grader Worker {self.worker_id} 启动，等待任务...")

        while self._running:
            try:
                task_id, payload = task_manager.dequeue_task(
                    task_types=[TaskType.GRADE_BATCH, TaskType.GRADE_SINGLE],
                    priorities=[1, 2, 3],
                    timeout=2,
                    worker_id=self.worker_id,
                )

                if task_id is None:
                    continue

                logger.info(f"Worker {self.worker_id} 获取任务: {task_id}")
                self.process_task(task_id, payload)

            except Exception as e:
                logger.error(f"Worker {self.worker_id} 处理任务异常: {e}", exc_info=True)
                time.sleep(1)

        logger.info(f"Grader Worker {self.worker_id} 已停止")


def main():
    """Worker启动入口"""
    import argparse

    parser = argparse.ArgumentParser(description="Grader Worker")
    parser.add_argument("--worker-id", type=str, default=None, help="Worker ID")
    parser.add_argument("--gpu", type=int, default=None, help="GPU ID")
    parser.add_argument("--poll-interval", type=float, default=1.0, help="轮询间隔(秒)")
    parser.add_argument("--heartbeat-interval", type=int, default=10, help="心跳间隔(秒)")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    worker = GraderWorker(
        worker_id=args.worker_id,
        gpu_id=args.gpu,
        poll_interval=args.poll_interval,
        heartbeat_interval=args.heartbeat_interval,
    )
    worker.run()


if __name__ == "__main__":
    main()