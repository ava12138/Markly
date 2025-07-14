"""
OCR Service Manager (local)
"""
import logging
import uuid
import atexit
import threading
from multiprocessing import Process, Queue
from PIL import Image
import os
import time  # Added for time.time()

from .worker import start_worker
from utils.image_utils import image_to_base64_uri

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class OCRService:
    _instance = None
    _process = None
    _task_queue = None
    _result_queue = None
    _is_stopping = False  # 新增：停止状态标志
    
    # 配置参数
    DEFAULT_TASK_TIMEOUT = int(os.getenv("OCR_TASK_TIMEOUT", "300"))  # 默认5分钟超时

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super(OCRService, cls).__new__(cls)
            cls._instance._initialized = False
        elif cls._instance._is_stopping:
            # 如果正在停止，不要重新创建实例
            logger.info("OCR服务正在停止中，不创建新实例")
            return cls._instance
        elif cls._instance._process and not cls._instance._process.is_alive():
            # 如果进程已死，重置实例
            logger.warning("检测到OCR服务进程已死，重置实例")
            cls._instance._initialized = False
            
        return cls._instance

    def __init__(self, model_name="prithivMLmods/Qwen2-VL-OCR-2B-Instruct"):
        if self._initialized or self._is_stopping:
            return
        
        logger.info("正在初始化本地OCR服务...")
        self.model_name = os.getenv("OCR_MODEL_NAME", model_name)
        self._task_queue = Queue()
        self._result_queue = Queue()
        self._is_stopping = False
        # 🔧 OPTIMIZATION: 移除严格的线程锁，改为轻量级并发控制
        # self._recognition_lock = threading.Lock()  # 移除全局锁
        self._active_tasks = {}  # 跟踪活跃任务，避免重复提交
        self._task_lock = threading.Lock()  # 轻量级任务管理锁
        
        self.start_service()
        # atexit.register(self.stop_service) # 由FastAPI的shutdown事件接管
        self._initialized = True

    def recognize(self, image: Image.Image, prompt: str) -> str:
        """OCR图像识别"""
        # 检查是否正在停止
        if self._is_stopping:
            logger.warning("OCR服务正在停止中，无法处理识别请求")
            return "OCR服务正在停止中，无法处理识别请求"
        
        # 🔧 OPTIMIZATION: 使用轻量级并发控制替代全局锁
        task_id = str(uuid.uuid4())
        
        # 只在任务管理时使用短暂的锁，不阻塞整个识别过程
        with self._task_lock:
            self._active_tasks[task_id] = {"start_time": time.time(), "status": "submitted"}
        
        try:
            # 检查进程状态
            if not self._process or not self._process.is_alive():
                if self._is_stopping:
                    logger.warning("OCR服务正在停止中，无法重新启动")
                    return "OCR服务正在停止中，无法重新启动"
                logger.warning("进程已停止，重新启动服务")
                self.start_service()
            
            # 直接在内存中将图片转为Base64 URI
            image_uri = image_to_base64_uri(image)
            
            self._task_queue.put((task_id, image_uri, prompt))

            # 等待结果，设置120秒超时
            res_id, result_text = self._result_queue.get(timeout=self.DEFAULT_TASK_TIMEOUT)
            
            if res_id != task_id:
                logger.error(f"任务ID不匹配！预期: {task_id}, 收到: {res_id}")
                return f"错误：任务ID不匹配"

            # 清理任务记录
            with self._task_lock:
                self._active_tasks.pop(task_id, None)
            
            # 任务完成后进行状态检查
            self._post_task_cleanup()
            
            return result_text

        except Exception as e:
            logger.error(f"OCR识别服务出错: {e}")
            
            # 清理失败的任务记录
            with self._task_lock:
                self._active_tasks.pop(task_id, None)
            
            # 检查进程状态
            if not self._is_stopping:
                process_alive = self._process and self._process.is_alive()
                if not process_alive:
                    logger.error("OCR工作进程已死，尝试重启")
                    self.start_service()
                
            return f"识别服务发生错误: {e}"


    def stop_service(self):
        """停止OCR服务"""
        logger.info("正在停止OCR服务...")
        self._is_stopping = True  # 设置停止状态
        
        if self._process and self._process.is_alive():
            logger.info("停止OCR服务工作进程")
            try:
                self._task_queue.put(None)  # 发送停止信号
                self._process.join(timeout=10)  # 等待进程优雅退出
                if self._process.is_alive():
                    logger.warning("工作进程强制终止")
                    self._process.terminate()
                    self._process.join(timeout=5)  # 等待终止完成
            except Exception as e:
                logger.error(f"停止工作进程时出错: {e}")
                if self._process.is_alive():
                    self._process.terminate()
        
        # 清理资源
        self._process = None
        self._task_queue = None
        self._result_queue = None
        self._initialized = False
        
        logger.info("OCR服务已成功停止")

    def start_service(self):
        """启动OCR服务"""
        if self._is_stopping:
            logger.info("OCR服务正在停止中，无法启动")
            return
            
        if self._process and self._process.is_alive():
            logger.info("OCR服务已在运行")
            return
            
        logger.info("启动OCR服务工作进程")
        self._process = Process(
            target=start_worker,
            args=(self.model_name, self._task_queue, self._result_queue),
            daemon=True
        )
        self._process.start()

    def _post_task_cleanup(self):
        """任务完成后的清理和状态检查"""
        try:
            # 检查队列状态
            task_queue_size = self._task_queue.qsize()
            result_queue_size = self._result_queue.qsize()
            
            if task_queue_size > 0:
                logger.warning(f"任务队列中还有 {task_queue_size} 个未处理任务")
            
            if result_queue_size > 0:
                logger.warning(f"结果队列中还有 {result_queue_size} 个未取出的结果")
                # 清理残留的结果
                while not self._result_queue.empty():
                    try:
                        old_result = self._result_queue.get_nowait()
                        logger.debug(f"清理残留结果: {old_result[0]}")
                    except:
                        break
            
            # 检查进程状态
            if self._process and not self._process.is_alive():
                logger.warning("检测到进程在任务完成后死亡")
                
        except Exception as e:
            logger.debug(f"状态清理时出现警告: {e}")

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