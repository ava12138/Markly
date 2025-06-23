"""
OCR Worker Process (local)
"""
import logging
import time
from multiprocessing import Queue
import torch

from transformers import pipeline

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class OCRWorker:
    """
    一个在独立进程中运行的OCR工作器，负责加载模型并处理识别任务。
    """
    def __init__(self, model_name: str, task_queue: Queue, result_queue: Queue):
        self.model_name = model_name
        self.task_queue = task_queue
        self.result_queue = result_queue
        self.pipeline = None
        self._load_model()

    def _load_model(self):
        """
        加载OCR模型到当前进程的内存和GPU中。
        """
        try:
            logger.info(f"[Worker] 开始加载本地OCR模型: {self.model_name}")
            start_time = time.time()
            self.pipeline = pipeline(
                "image-text-to-text",
                model=self.model_name,
                trust_remote_code=True,
                device=0
            )
            end_time = time.time()
            logger.info(f"[Worker] 本地OCR模型加载成功！耗时: {end_time - start_time:.2f} 秒。")
        except Exception as e:
            logger.error(f"[Worker] 本地OCR模型 '{self.model_name}' 加载失败: {e}", exc_info=True)
            self.pipeline = None

    def _parse_result(self, result: list) -> str:
        """
        从pipeline返回的复杂结构中解析出最终的文本结果。
        """
        try:
            if isinstance(result, list) and result:
                first_result = result[0]
                if 'generated_text' in first_result:
                    generated_text = first_result['generated_text']
                    if isinstance(generated_text, list):
                        for message in generated_text:
                            if isinstance(message, dict) and message.get('role') == 'assistant':
                                content = message.get('content', '')
                                if content:
                                    return content.replace('<|im_end|>', '').strip()
                    elif isinstance(generated_text, str):
                         assistant_part = generated_text.split("assistant\n")
                         if len(assistant_part) > 1:
                            return assistant_part[1].strip()
                         return generated_text.strip()
            return "未能从模型结果中解析出有效文本。"
        except Exception as e:
            logger.error(f"[Worker] 解析OCR结果时出错: {e}", exc_info=True)
            return "解析模型返回结果时出错。"

    def run(self):
        """
        启动工作循环，持续从任务队列获取任务并处理。
        """
        if not self.pipeline:
            logger.error("[Worker] 模型未能成功加载，工作进程无法启动。")
            return

        logger.info("[Worker] OCR工作进程已启动，等待任务...")
        while True:
            try:
                task = self.task_queue.get()
                if task is None:
                    logger.info("[Worker] 收到停止信号，正在关闭。")
                    break

                task_id, image_uri, prompt = task
                logger.info(f"[Worker] 收到任务 {task_id}，正在处理图片URI。")

                messages = [{"role": "user", "content": [{"type": "image", "url": image_uri}, {"type": "text", "text": prompt}]}]
                
                result = self.pipeline(text=messages)
                parsed_text = self._parse_result(result)

                logger.info(f"[Worker] 任务 {task_id} 处理完成。")
                self.result_queue.put((task_id, parsed_text))

                if torch.cuda.is_available():
                    torch.cuda.empty_cache()

            except Exception as e:
                logger.error(f"[Worker] 处理任务时发生未知错误: {e}", exc_info=True)
                if 'task_id' in locals():
                    self.result_queue.put((task_id, f"工作进程发生错误: {e}"))
        
        logger.info("[Worker] 工作进程已停止。")


def start_worker(model_name: str, task_queue: Queue, result_queue: Queue):
    """
    作为新进程入口的函数。
    """
    worker = OCRWorker(model_name, task_queue, result_queue)
    worker.run() 