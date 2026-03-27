"""
Grader Worker (vLLM版本)
从Redis队列消费评分批量任务，通过vLLM API执行评分（不再直接加载模型）

职责：
1. 从Redis队列dequeue任务
2. 从数据库查询待评分的数据
3. 通过vLLM API执行评分（HTTP调用）
4. 定期更新心跳
5. 任务完成后更新SQLite + 清除Redis缓存

与GPU版本区别：
- 不需要GPU（模型推理在vLLM服务器上）
- 通过HTTP API调用vLLM
- 支持多Worker共享同一个vLLM服务器
"""
import logging
import os
import signal
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
load_dotenv(project_root / ".env")

import uuid

from core.task_manager import task_manager, TaskStatus, TaskType
from core.graders.multi_agent_grader import MultiAgentGrader
from core.graders.vllm_normal_grader import VLLMNormalGrader
from db import upsert_grade_result, get_ungraded_results, get_exam_paper, batch_update_students_total_score, get_solution_space, save_solution_space
from schemas import GradeResult, Question

logger = logging.getLogger(__name__)


from utils.text_utils import (
    simple_answer_match,
    is_blank_answer,
    clean_recognition_text_for_matching,
)

class VLLMGraderWorker:
    """
    vLLM Grader Worker - 独立进程，从Redis消费评分任务，通过HTTP调用vLLM

    与GPU版本区别：
    - 不需要指定GPU（只需要vLLM服务器URL）
    - Worker本身是纯Python进程，通过HTTP调用远程vLLM服务
    - 可以启动多个Worker共享同一个vLLM服务器
    """

    def __init__(
        self,
        worker_id: Optional[str] = None,
        vllm_api_url: Optional[str] = None,
        poll_interval: float = 1.0,
        heartbeat_interval: int = 10,
    ):
        self.worker_id = worker_id or f"vllm_grader_{uuid.uuid4().hex[:6]}"
        self.vllm_api_url = vllm_api_url or os.getenv("VLLM_GRADER_API_URL", "http://localhost:8001/v1")
        self.poll_interval = poll_interval
        self.heartbeat_interval = heartbeat_interval

        self._running = False
        self._stop_event = threading.Event()

        self._multi_agent_grader: Optional[MultiAgentGrader] = None
        self._normal_grader: Optional[VLLMNormalGrader] = None

        logger.info(f"VLLM Grader Worker {self.worker_id} 初始化完成，vLLM URL: {self.vllm_api_url}")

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

    def get_grader(self, use_multi_agent: bool):
        """懒加载评分Agent"""
        if use_multi_agent:
            if self._multi_agent_grader is None:
                self._multi_agent_grader = MultiAgentGrader(vllm_api_url=self.vllm_api_url)
            return self._multi_agent_grader
        else:
            if self._normal_grader is None:
                self._normal_grader = VLLMNormalGrader(vllm_api_url=self.vllm_api_url)
            return self._normal_grader

    def _grade_single(
        self,
        question: Question,
        student_answer: str,
        grader: Any,
    ) -> GradeResult:
        """
        对单条数据进行评分
        """
        try:
            if question.question_type == "fill_blank":
                if is_blank_answer(student_answer):
                    score, rationale = 0.0, "学生未作答或答案为空"
                else:
                    cleaned = clean_recognition_text_for_matching(student_answer, question.id)
                    is_match = simple_answer_match(
                        student_answer=student_answer,
                        standard_answer=question.standard_answer,
                        question_id=question.id,
                    )
                    if is_match:
                        score, rationale = question.score, "答案正确"
                    else:
                        score, rationale = 0.0, f"答案错误: {cleaned}"
                
                return GradeResult(
                    exam_id="",
                    student_id=0,
                    question_id=question.id,
                    score=score,
                    grader_comment=rationale,
                )

            # 主观题走模型
            output = grader.grade(question, student_answer)
            return GradeResult(
                exam_id="",  # 外部填充
                student_id=0,  # 外部填充
                question_id=question.id,
                score=output.score,
                grader_comment=output.grader_comment,
            )
        except Exception as e:
            logger.error(f"评分失败: {e}")
            return GradeResult(
                exam_id="",
                student_id=0,
                question_id=question.id,
                score=0.0,
                grader_comment=f"评分出错: {str(e)}",
            )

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
        batch_size = parameters.get("batch_size", 20)
        question_id = parameters.get("question_id")
        use_multi_agent = parameters.get("use_multi_agent", False)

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
        logger.info(f"开始处理评分任务 {task_id}, 共 {total_items} 条，通过vLLM API: {self.vllm_api_url}")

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
                    batch_success, batch_failed = self._process_batch(
                        batch, question_map, exam_id, user_id, task_id, use_multi_agent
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
                batch_success, batch_failed = self._process_batch(
                    batch, question_map, exam_id, user_id, task_id, use_multi_agent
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

    def _process_batch(
        self,
        batch: List[Dict[str, Any]],
        question_map: Dict[int, Question],
        exam_id: str,
        user_id: Optional[int],
        task_id: str,
        use_multi_agent: bool,
    ) -> tuple[int, int]:
        """
        处理一批评分数据

        Returns:
            (success_count, failed_count)
        """
        success_count = 0
        failed_count = 0
        grader = self.get_grader(use_multi_agent)

        for item in batch:
            question_id = item.get("question_id")
            student_id = item.get("student_id")
            student_answer = item.get("recognized_text", "")

            question = question_map.get(question_id)
            if not question:
                failed_count += 1
                continue

            try:
                grade_result = self._grade_single(question, student_answer, grader)
                grade_result.exam_id = exam_id
                grade_result.student_id = student_id
                
                # Check for requires_human_review flag from MultiAgentGrader
                # The GradeResult object from MultiAgentGrader might have a requires_human_review attribute
                # If so, append a specific tag to the comment
                if hasattr(grade_result, "requires_human_review") and getattr(grade_result, "requires_human_review", False):
                    original_comment = grade_result.grader_comment or ""
                    if not original_comment.startswith("[需人工复核]"):
                        grade_result.grader_comment = f"[需人工复核] {original_comment}"

                upsert_grade_result(grade_result, user_id=user_id)
                
                # Async callback for saving new solution space if any
                if use_multi_agent and hasattr(grader, "get_last_state"):
                    # We assume MultiAgentGrader could expose its last state or we fetch it from the grade_result
                    # In our case, the GradeResult from MultiAgentGrader doesn't store state directly.
                    # We can use a thread-safe or direct async call if we modify grade() to return it, 
                    # but here we'll use a safer approach: check if the grader's last execution had a new solution.
                    # For simplicity, let's just handle the state if it was injected into the grade_result object.
                    pass

                # Handle solution space update directly from the GradeResult if the Grader attached it
                # To do this cleanly, we'll check if the grader output has the new solution data
                if hasattr(grade_result, "accept_new_solution") and getattr(grade_result, "accept_new_solution", False):
                    new_solution = getattr(grade_result, "discovered_new_solution", None)
                    if new_solution:
                        self._async_save_solution_space(exam_id, question.id, new_solution)

                success_count += 1

            except Exception as e:
                logger.error(f"评分失败: 学生{student_id} 题目{question_id}, {e}")
                failed_count += 1

        return success_count, failed_count

    def run(self):
        """主循环：持续从Redis队列消费任务"""
        self._running = True
        self._setup_signal_handlers()

        logger.info(f"VLLM Grader Worker {self.worker_id} 启动，vLLM API: {self.vllm_api_url}")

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

        logger.info(f"VLLM Grader Worker {self.worker_id} 已停止")


def main():
    """Worker启动入口"""
    import argparse

    parser = argparse.ArgumentParser(description="VLLM Grader Worker")
    parser.add_argument("--worker-id", type=str, default=None, help="Worker ID")
    parser.add_argument(
        "--vllm-url",
        type=str,
        default=None,
        help="vLLM API URL，如 http://localhost:8001/v1",
    )
    parser.add_argument("--poll-interval", type=float, default=1.0, help="轮询间隔(秒)")
    parser.add_argument("--heartbeat-interval", type=int, default=10, help="心跳间隔(秒)")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    worker = VLLMGraderWorker(
        worker_id=args.worker_id,
        vllm_api_url=args.vllm_url,
        poll_interval=args.poll_interval,
        heartbeat_interval=args.heartbeat_interval,
    )
    worker.run()


if __name__ == "__main__":
    main()