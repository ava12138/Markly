"""
OCR Service Manager (local)
"""
import logging
import uuid
import threading
from multiprocessing import Process, Queue
from PIL import Image
import os
import time  # Added for time.time()
from dotenv import load_dotenv

load_dotenv()  # 加载.env配置

from .worker import start_worker
from utils.image_utils import image_to_base64_uri

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class OCRService:
    _instance = None
    _is_stopping = False
    DEFAULT_TASK_TIMEOUT = int(os.getenv("OCR_TASK_TIMEOUT", "300"))

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super(OCRService, cls).__new__(cls)
            cls._instance._initialized = False
        elif cls._instance._is_stopping:
            logger.info("OCR服务正在停止中，不创建新实例")
            return cls._instance
        return cls._instance

    def __init__(self, model_name="prithivMLmods/Qwen2-VL-OCR-2B-Instruct"):
        if self._initialized or self._is_stopping:
            return
        logger.info("正在初始化本地OCR服务...")
        self._workers = {}  # 模型名 -> {processes, task_queue, result_queue}
        self._task_lock = threading.Lock()
        self._active_tasks = {}
        self._is_stopping = False
        self.model_name = os.getenv("OCR_MODEL_NAME", model_name)
        # 从.env读取默认模型列表和混合策略
        self.default_models = [m.strip() for m in os.getenv("OCR_MODELS", self.model_name).split(",") if m.strip()]
        self.default_strategy = os.getenv("OCR_STRATEGY", "first")
        # 自动注册所有模型
        for model in self.default_models:
            self.register_worker(model)
        self._initialized = True

    def _get_worker_count(self, model_name: str) -> int:
        """
        从环境变量读取指定模型的worker数量，未配置则返回1
        """
        env_key = f"OCR_WORKERS_{model_name}"
        count = os.getenv(env_key)
        if count is not None:
            try:
                return max(1, int(count))
            except Exception:
                logger.warning(f"环境变量 {env_key} 格式错误，使用默认1")
        return 1

    def register_worker(self, model_name: str, num_workers: int = None):
        """
        注册一个模型的多个worker，worker数量可从参数或.env读取
        """
        if model_name in self._workers:
            logger.info(f"模型 {model_name} 已注册")
            return
        if num_workers is None:
            num_workers = self._get_worker_count(model_name)
        task_queue = Queue()
        result_queue = Queue()
        processes = []
        for i in range(num_workers):
            process = Process(
                target=start_worker,
                args=(model_name, task_queue, result_queue),
                daemon=True
            )
            process.start()
            processes.append(process)
            logger.info(f"已启动模型 {model_name} 的worker进程 {i+1}/{num_workers}")
        self._workers[model_name] = {
            "processes": processes,
            "task_queue": task_queue,
            "result_queue": result_queue
        }
        logger.info(f"已注册模型 {model_name} 的 {num_workers} 个worker")

    def stop_worker(self, model_name: str):
        """
        停止并移除指定模型的所有worker
        """
        info = self._workers.get(model_name)
        if not info:
            return
        processes = info["processes"]
        task_queue = info["task_queue"]
        for _ in processes:
            try:
                task_queue.put(None)
            except Exception:
                pass
        for process in processes:
            if process.is_alive():
                try:
                    process.join(timeout=10)
                    if process.is_alive():
                        process.terminate()
                        process.join(timeout=5)
                except Exception as e:
                    logger.error(f"停止worker时出错: {e}")
                    if process.is_alive():
                        process.terminate()
        del self._workers[model_name]
        logger.info(f"已停止并移除模型 {model_name} 的所有worker")

    def recognize(self, image: Image.Image, prompt: str, model_names=None, strategy=None) -> str:
        """
        OCR图片识别，支持多模型混合识别。兼容单模型单worker用法。
        model_names: 指定模型名列表，若为None则用默认配置。
        strategy: 混合策略，若为None则用默认配置。
        """
        if self._is_stopping:
            logger.warning("OCR服务正在停止中，无法处理识别请求")
            return "OCR服务正在停止中，无法处理识别请求"
        # 优先用调用参数，否则用默认配置
        if model_names is None:
            model_names = self.default_models
        if strategy is None:
            strategy = self.default_strategy
        results = []
        for m in model_names:
            if m not in self._workers:
                self.register_worker(m)
            info = self._workers[m]
            task_id = str(uuid.uuid4())
            image_uri = image_to_base64_uri(image)
            info["task_queue"].put((task_id, image_uri, prompt))
            try:
                res_id, result_text = info["result_queue"].get(timeout=self.DEFAULT_TASK_TIMEOUT)
                if res_id != task_id:
                    logger.error(f"任务ID不匹配！预期: {task_id}, 收到: {res_id}")
                    result_text = "任务ID不匹配"
                results.append(result_text)
            except Exception as e:
                logger.error(f"模型 {m} 识别服务出错: {e}")
                results.append(f"模型 {m} 识别服务出错: {e}")
        # 混合策略
        if strategy == "first":
            return results[0]
        elif strategy == "vote":
            from collections import Counter
            return Counter(results).most_common(1)[0][0]
        elif strategy == "max_conf":
            best = ""
            best_conf = -1
            for r in results:
                if "|||" in r:
                    content, conf = r.rsplit("|||", 1)
                    try:
                        conf = float(conf)
                        if conf > best_conf:
                            best = content
                            best_conf = conf
                    except:
                        continue
            return best if best else results[0]
        else:
            return results[0]

    def stop_service(self):
        """
        停止所有OCR worker服务
        """
        logger.info("正在停止所有OCR worker服务...")
        self._is_stopping = True
        for m in list(self._workers.keys()):
            self.stop_worker(m)
        self._initialized = False
        logger.info("所有OCR worker服务已停止")

    def start_service(self):
        """
        启动主模型worker（兼容原有接口）
        """
        if self._is_stopping:
            logger.info("OCR服务正在停止中，无法启动")
            return
        if self.model_name not in self._workers:
            self.register_worker(self.model_name)
        else:
            info = self._workers[self.model_name]
            for process in info["processes"]:
                if not process.is_alive():
                    self.stop_worker(self.model_name)
                    self.register_worker(self.model_name)
                    break

    def _post_task_cleanup(self):
        """
        任务完成后的清理和状态检查（保留原有结构，兼容单worker）
        """
        pass

def get_ocr_service(**kwargs) -> OCRService:
    """
    获取OCR服务实例。
    使用OCRService类自身的单例模式。
    
    Args:
        **kwargs: 传递给OCRService的参数
        
    Returns:
        OCRService: OCR服务实例
    """
    return OCRService(**kwargs) 