"""
OCR Worker
从Redis队列消费OCR批量任务，执行识别逻辑

职责：
1. 从Redis队列dequeue任务
2. 从数据库查询待处理的图片列表
3. 执行OCR识别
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
from core.ocr import perform_ocr
from db import upsert_ocr_result, get_unrecognized_images
from schemas import OcrResult

logger = logging.getLogger(__name__)


class OCRWorker:
    """
    OCR Worker - 独立进程，从Redis消费OCR任务
    """

    def __init__(
        self,
        worker_id: Optional[str] = None,
        gpu_id: Optional[int] = None,
        poll_interval: float = 1.0,
        heartbeat_interval: int = 10,
    ):
        self.worker_id = worker_id or f"ocr_worker_{uuid.uuid4().hex[:6]}"
        self.gpu_id = gpu_id
        self.poll_interval = poll_interval
        self.heartbeat_interval = heartbeat_interval

        self._running = False
        self._stop_event = threading.Event()

        if gpu_id is not None:
            os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu_id)
            logger.info(f"Worker {self.worker_id} 设置 GPU {gpu_id}")

        logger.info(f"OCR Worker {self.worker_id} 初始化完成")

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

    def process_task(self, task_id: str, payload: Dict[str, Any]) -> bool:
        """
        处理单个OCR任务

        Args:
            task_id: 任务ID
            payload: 任务数据（只含元数据）

        Returns:
            True if success
        """
        exam_id = payload.get("exam_id")
        parameters = payload.get("parameters", {})
        mode = parameters.get("mode", "local")
        batch_size = parameters.get("batch_size", 8)
        question_id = parameters.get("question_id")

        if not exam_id:
            logger.error(f"任务 {task_id} 缺少 exam_id")
            task_manager.finish_task(task_id, error_message="缺少exam_id", success=False)
            return False

        unrecognized_images = get_unrecognized_images(exam_id, question_id)

        if not unrecognized_images:
            logger.warning(f"任务 {task_id} 没有未识别图片")
            task_manager.finish_task(task_id, success=True)
            return True

        total_items = len(unrecognized_images)
        logger.info(f"开始处理OCR任务 {task_id}, 共 {total_items} 张图片")

        success_count = 0
        failed_count = 0
        processed_items = 0
        
        batch_success = 0
        batch_failed = 0

        heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop,
            args=(task_id,),
            daemon=True,
        )
        heartbeat_thread.start()

        try:
            for i, item in enumerate(unrecognized_images):
                if not self._running:
                    logger.warning(f"Worker {self.worker_id} 被强制停止，任务 {task_id} 未完成")
                    return False

                student_id = item["student_id"]
                question_id_item = item["question_id"]
                full_path = item["full_path"]

                img_path = Path(full_path)
                if not img_path.exists():
                    logger.warning(f"图片文件不存在: {full_path}")
                    failed_count += 1
                    batch_failed += 1
                    processed_items += 1
                    if processed_items % batch_size == 0:
                        task_manager.update_progress(task_id, batch_size, batch_success, batch_failed)
                        logger.info(f"OCR进度: [{processed_items}/{total_items}] 成功 {success_count}, 失败 {failed_count}")
                        batch_success = 0
                        batch_failed = 0
                    continue

                try:
                    from PIL import Image
                    from io import BytesIO

                    with open(img_path, "rb") as f:
                        img_bytes = f.read()

                    image = Image.open(BytesIO(img_bytes))

                    text = perform_ocr(
                        image, mode, question_type=item.get("question_type")
                    )

                    result = OcrResult(
                        exam_id=exam_id,
                        student_id=student_id,
                        question_id=question_id_item,
                        recognized_text=text,
                    )
                    upsert_ocr_result(result)

                    success_count += 1
                    batch_success += 1
                    processed_items += 1

                    if processed_items % batch_size == 0:
                        task_manager.update_progress(
                            task_id, batch_size, batch_success, batch_failed
                        )
                        logger.info(
                            f"OCR进度: [{processed_items}/{total_items}] "
                            f"成功 {success_count}, 失败 {failed_count}"
                        )
                        batch_success = 0
                        batch_failed = 0

                except Exception as e:
                    logger.error(f"OCR处理失败: 学生{student_id} 题目{question_id_item}, {e}")
                    failed_count += 1
                    batch_failed += 1
                    processed_items += 1
                    if processed_items % batch_size == 0:
                        task_manager.update_progress(task_id, batch_size, batch_success, batch_failed)
                        logger.info(f"OCR进度: [{processed_items}/{total_items}] 成功 {success_count}, 失败 {failed_count}")
                        batch_success = 0
                        batch_failed = 0

            remaining = processed_items % batch_size
            if remaining > 0 and (batch_success > 0 or batch_failed > 0):
                task_manager.update_progress(
                    task_id, remaining, batch_success, batch_failed
                )

            task_manager.finish_task(task_id, success=True)
            logger.info(
                f"任务 {task_id} 完成: 成功 {success_count}, 失败 {failed_count}"
            )
            return True

        except Exception as e:
            error_msg = f"OCR任务 {task_id} 执行失败: {e}"
            logger.error(error_msg)
            task_manager.finish_task(task_id, error_message=error_msg, success=False)
            return False

    def run(self):
        """主循环：持续从Redis队列消费任务"""
        self._running = True
        self._setup_signal_handlers()

        logger.info(f"OCR Worker {self.worker_id} 启动，等待任务...")

        while self._running:
            try:
                task_id, payload = task_manager.dequeue_task(
                    task_types=[TaskType.OCR_BATCH, TaskType.OCR_SINGLE],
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

        logger.info(f"OCR Worker {self.worker_id} 已停止")


def main():
    """Worker启动入口"""
    import argparse

    parser = argparse.ArgumentParser(description="OCR Worker")
    parser.add_argument("--worker-id", type=str, default=None, help="Worker ID")
    parser.add_argument("--gpu", type=int, default=None, help="GPU ID")
    parser.add_argument("--poll-interval", type=float, default=1.0, help="轮询间隔(秒)")
    parser.add_argument("--heartbeat-interval", type=int, default=10, help="心跳间隔(秒)")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    worker = OCRWorker(
        worker_id=args.worker_id,
        gpu_id=args.gpu,
        poll_interval=args.poll_interval,
        heartbeat_interval=args.heartbeat_interval,
    )
    worker.run()


if __name__ == "__main__":
    main()