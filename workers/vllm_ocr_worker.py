"""
OCR Worker (vLLM版本)
从Redis队列消费OCR任务，通过vLLM API执行OCR识别（不再直接加载模型）

职责：
1. 从Redis队列dequeue任务
2. 从数据库查询待处理的图片列表
3. 通过vLLM API执行OCR识别（HTTP调用）
4. 定期更新心跳
5. 任务完成后更新SQLite + 清除Redis缓存

与GPU版本区别：
- 不需要GPU（模型推理在vLLM服务器上）
- 通过HTTP API调用vLLM
- 可以启动多个Worker共享同一个vLLM服务器
"""
import base64
import logging
import os
import signal
import sys
import threading
import time
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
load_dotenv(project_root / ".env")

import uuid
from PIL import Image

from core.task_manager import task_manager, TaskStatus, TaskType
from core.vllm_client import VLLMClient
from db import upsert_ocr_result, get_unrecognized_images, get_exam_paper
from schemas import OcrResult
from core.ocr.postprocess import postprocess_ocr

logger = logging.getLogger(__name__)


class VLLMOCRWorker:
    """
    vLLM OCR Worker - 独立进程，从Redis消费OCR任务，通过HTTP调用vLLM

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
        self.worker_id = worker_id or f"vllm_ocr_{uuid.uuid4().hex[:6]}"
        self.vllm_api_url = vllm_api_url or os.getenv("VLLM_OCR_API_URL", "http://localhost:8003/v1")
        self.poll_interval = poll_interval
        self.heartbeat_interval = heartbeat_interval

        self._running = False
        self._stop_event = threading.Event()

        self._vllm_client: Optional[VLLMClient] = None

        logger.info(f"VLLM OCR Worker {self.worker_id} 初始化完成，vLLM URL: {self.vllm_api_url}")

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

    @property
    def vllm_client(self) -> VLLMClient:
        """懒加载vLLM客户端"""
        if self._vllm_client is None:
            self._vllm_client = VLLMClient(api_url=self.vllm_api_url)
        return self._vllm_client

    def _encode_image_to_base64(self, image_path: str) -> Optional[str]:
        """
        将图片编码为base64字符串

        Args:
            image_path: 图片路径

        Returns:
            base64编码的字符串，或None（如果失败）
        """
        try:
            with Image.open(image_path) as img:
                if img.mode != "RGB":
                    img = img.convert("RGB")
                buffer = BytesIO()
                img.save(buffer, format="JPEG", quality=85)
                return base64.b64encode(buffer.getvalue()).decode("utf-8")
        except Exception as e:
            logger.error(f"图片编码失败 {image_path}: {e}")
            return None

    def _ocr_single_image(
        self,
        image_path: str,
        question_id: Optional[int] = None,
    ) -> str:
        """
        对单张图片执行OCR识别

        Args:
            image_path: 图片路径
            question_id: 题目ID（用于提示）

        Returns:
            识别的文本
        """
        try:
            base64_image = self._encode_image_to_base64(image_path)
            if not base64_image:
                return ""

            messages = [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{base64_image}"
                            }
                        },
                        {
                            "type": "text",
                            "text": "请识别这张图片中的文字内容，只输出文字，不要其他解释。"
                        }
                    ]
                }
            ]

            response = self.vllm_client.chat(
                messages=messages,
                temperature=0.1,
                max_tokens=2048,
            )

            return response.strip() if response else ""

        except Exception as e:
            logger.error(f"OCR识别失败 {image_path}: {e}")
            return ""

    def process_task(self, task_id: str, payload: Dict[str, Any]) -> bool:
        """
        处理单个OCR任务

        Args:
            task_id: 任务ID
            payload: 任务数据

        Returns:
            True if success
        """
        exam_id = payload.get("exam_id")
        parameters = payload.get("parameters", {})
        batch_size = parameters.get("batch_size", 20)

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

        unrecognized_images = get_unrecognized_images(exam_id)

        if not unrecognized_images:
            logger.warning(f"任务 {task_id} 没有未识别图片")
            task_manager.finish_task(task_id, success=True)
            return True

        total_items = len(unrecognized_images)
        logger.info(f"开始处理OCR任务 {task_id}, 共 {total_items} 条，通过vLLM API: {self.vllm_api_url}")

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
            for item in unrecognized_images:
                if not self._running:
                    logger.warning(f"Worker {self.worker_id} 被强制停止，任务 {task_id} 未完成")
                    return False

                batch.append(item)

                if len(batch) == batch_size:
                    batch_success, batch_failed = self._process_batch(
                        batch, exam_id, question_map, task_id
                    )
                    success_count += batch_success
                    failed_count += batch_failed

                    task_manager.update_progress(
                        task_id, len(batch), batch_success, batch_failed
                    )
                    logger.info(
                        f"OCR进度: 成功 {success_count}, 失败 {failed_count}"
                    )
                    batch = []

            if batch:
                batch_success, batch_failed = self._process_batch(
                    batch, exam_id, question_map, task_id
                )
                success_count += batch_success
                failed_count += batch_failed
                task_manager.update_progress(
                    task_id, len(batch), batch_success, batch_failed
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

    def _process_batch(
        self,
        batch: List[Dict[str, Any]],
        exam_id: str,
        question_map: Dict[int, Any],
        task_id: str,
    ) -> tuple[int, int]:
        """
        处理一批OCR数据

        Returns:
            (success_count, failed_count)
        """
        success_count = 0
        failed_count = 0

        for item in batch:
            image_id = item.get("id")
            image_path = item.get("full_path", "")
            question_id = item.get("question_id")
            student_id = item.get("student_id")
            question_type = item.get("question_type")

            if not image_path:
                failed_count += 1
                continue

            try:
                raw_text = self._ocr_single_image(image_path, question_id)
                recognized_text = postprocess_ocr(raw_text, question_id=question_id, question_type=question_type)

                ocr_result = OcrResult(
                    exam_id=exam_id,
                    student_id=student_id,
                    question_id=question_id,
                    recognized_text=recognized_text,
                    confidence=0.9 if recognized_text else 0.0,
                )

                upsert_ocr_result(ocr_result)
                success_count += 1

            except Exception as e:
                logger.error(f"OCR处理失败: 图片ID={image_id}, {e}")
                failed_count += 1

        return success_count, failed_count

    def run(self):
        """主循环：持续从Redis队列消费任务"""
        self._running = True
        self._setup_signal_handlers()

        logger.info(f"VLLM OCR Worker {self.worker_id} 启动，vLLM API: {self.vllm_api_url}")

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

        logger.info(f"VLLM OCR Worker {self.worker_id} 已停止")


def main():
    """Worker启动入口"""
    import argparse

    parser = argparse.ArgumentParser(description="VLLM OCR Worker")
    parser.add_argument("--worker-id", type=str, default=None, help="Worker ID")
    parser.add_argument(
        "--vllm-url",
        type=str,
        default=None,
        help="vLLM API URL，如 http://localhost:8003/v1",
    )
    parser.add_argument("--poll-interval", type=float, default=1.0, help="轮询间隔(秒)")
    parser.add_argument("--heartbeat-interval", type=int, default=10, help="心跳间隔(秒)")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    worker = VLLMOCRWorker(
        worker_id=args.worker_id,
        vllm_api_url=args.vllm_url,
        poll_interval=args.poll_interval,
        heartbeat_interval=args.heartbeat_interval,
    )
    worker.run()


if __name__ == "__main__":
    main()
