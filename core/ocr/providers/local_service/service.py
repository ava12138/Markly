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
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from enum import Enum

load_dotenv()  # 加载.env配置

from .worker import start_worker

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class TaskStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"

@dataclass
class TaskProgress:
    task_id: str
    status: TaskStatus
    total_items: int
    completed_items: int
    success_count: int
    failed_count: int
    start_time: float
    end_time: Optional[float] = None
    error_message: Optional[str] = None
    
    @property
    def percentage(self) -> float:
        if self.total_items == 0:
            return 0.0
        return (self.completed_items / self.total_items) * 100
    
    @property
    def elapsed_time(self) -> float:
        end_time = self.end_time or time.time()
        return end_time - self.start_time
    
    @property
    def estimated_remaining_time(self) -> float:
        if self.completed_items == 0:
            return 0.0
        elapsed = self.elapsed_time
        rate = self.completed_items / elapsed
        remaining_items = self.total_items - self.completed_items
        return remaining_items / rate if rate > 0 else 0.0

class OCRProgressManager:
    """现代化的OCR进度管理器"""
    
    def __init__(self):
        self._lock = threading.Lock()
        self._tasks: Dict[str, TaskProgress] = {}
        self._cleanup_interval = 3600  # 1小时清理一次
        self._last_cleanup = time.time()
    
    def create_task(self, task_type: str = "single") -> str:
        """创建新任务"""
        task_id = f"{task_type}_{uuid.uuid4().hex[:8]}"
        with self._lock:
            self._tasks[task_id] = TaskProgress(
                task_id=task_id,
                status=TaskStatus.PENDING,
                total_items=1 if task_type == "single" else 0,
                completed_items=0,
                success_count=0,
                failed_count=0,
                start_time=time.time()
            )
        return task_id
    
    def start_batch_task(self, task_id: str, total_items: int) -> None:
        """开始批量任务"""
        with self._lock:
            if task_id in self._tasks:
                self._tasks[task_id].total_items = total_items
                self._tasks[task_id].status = TaskStatus.RUNNING
    
    def update_progress(self, task_id: str, completed: int = 1, success: int = 0, failed: int = 0) -> None:
        """更新进度"""
        with self._lock:
            if task_id in self._tasks:
                task = self._tasks[task_id]
                task.completed_items += completed
                task.success_count += success
                task.failed_count += failed
                
                if task.completed_items >= task.total_items:
                    task.status = TaskStatus.COMPLETED
                    task.end_time = time.time()
    
    def mark_task_failed(self, task_id: str, error_message: str) -> None:
        """标记任务失败"""
        with self._lock:
            if task_id in self._tasks:
                task = self._tasks[task_id]
                task.status = TaskStatus.FAILED
                task.error_message = error_message
                task.end_time = time.time()
    
    def get_progress(self, task_id: str) -> Optional[Dict[str, Any]]:
        """获取任务进度"""
        with self._lock:
            if task_id not in self._tasks:
                return None
            
            task = self._tasks[task_id]
            result = asdict(task)
            result['status'] = task.status.value
            result['percentage'] = task.percentage
            result['elapsed_time'] = task.elapsed_time
            result['estimated_remaining_time'] = task.estimated_remaining_time
            
            return result
    
    def cleanup_old_tasks(self) -> None:
        """清理旧任务"""
        current_time = time.time()
        if current_time - self._last_cleanup > self._cleanup_interval:
            with self._lock:
                # 保留最近1小时的任务
                cutoff_time = current_time - 3600
                old_tasks = [
                    task_id for task_id, task in self._tasks.items()
                    if task.end_time and task.end_time < cutoff_time
                ]
                for task_id in old_tasks:
                    del self._tasks[task_id]
                self._last_cleanup = current_time
    
    def get_all_tasks(self) -> Dict[str, Dict[str, Any]]:
        """获取所有任务信息"""
        with self._lock:
            result = {}
            for task_id, task in self._tasks.items():
                task_info = asdict(task)
                task_info['status'] = task.status.value
                task_info['percentage'] = task.percentage
                task_info['elapsed_time'] = task.elapsed_time
                task_info['estimated_remaining_time'] = task.estimated_remaining_time
                result[task_id] = task_info
            return result
    
    def mark_task_completed(self, task_id: str) -> None:
        """标记任务完成"""
        with self._lock:
            if task_id in self._tasks:
                task = self._tasks[task_id]
                task.status = TaskStatus.COMPLETED
                task.end_time = time.time()

# 全局进度管理器实例
progress_manager = OCRProgressManager()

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
        # 简化离线配置：优先使用 OCR_LOCAL_MODEL_NAME（本地路径，需包含config.json）
        # 若未设置则回退到 OCR_MODEL_NAME 或默认值
        self.model_name = os.getenv("OCR_LOCAL_MODEL_NAME") or os.getenv("OCR_MODEL_NAME", model_name)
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
            # 直接传递PIL Image对象，避免编码解码
            info["task_queue"].put((task_id, image, prompt))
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

    def recognize_batch(self, images: List[Image.Image], prompts: List[str], model_names=None, strategy=None, task_id: str = None) -> List[str]:
        """
        批量OCR图片识别，支持一次处理多张图片
        """
        if self._is_stopping:
            logger.warning("OCR服务正在停止中，无法处理批量识别请求")
            return ["OCR服务正在停止中，无法处理批量识别请求"] * len(images)
        
        if len(images) != len(prompts):
            logger.error("图片数量与提示词数量不匹配")
            return ["图片数量与提示词数量不匹配"] * len(images)
        
        # 优先用调用参数，否则用默认配置
        if model_names is None:
            model_names = self.default_models
        if strategy is None:
            strategy = self.default_strategy
        
        # 目前只支持单模型批处理，后续可扩展多模型
        model_name = model_names[0]
        if model_name not in self._workers:
            self.register_worker(model_name)
        
        info = self._workers[model_name]
        # 使用传入的task_id，如果没有则生成新的
        if task_id is None:
            task_id = str(uuid.uuid4())
        
        # 直接传递PIL Image对象列表，避免编码解码
        info["task_queue"].put((task_id, images, prompts))
        
        try:
            res_id, result_texts = info["result_queue"].get(timeout=self.DEFAULT_TASK_TIMEOUT)
            if res_id != task_id:
                logger.error(f"任务ID不匹配！预期: {task_id}, 收到: {res_id}")
                return ["任务ID不匹配"] * len(images)
            return result_texts
        except Exception as e:
            logger.error(f"批量识别服务出错: {e}")
            return [f"批量识别服务出错: {e}"] * len(images)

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