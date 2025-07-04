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
import base64
from io import BytesIO

from .worker import start_worker

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def _convert_image_to_base64_uri(image: Image.Image, format="JPEG") -> str:
    """将Pillow Image对象转换为Base64数据URI"""
    if format == "JPEG" and image.mode in ('RGBA', 'P'):
        image = image.convert('RGB')
    
    buffered = BytesIO()
    image.save(buffered, format=format)
    img_str = base64.b64encode(buffered.getvalue()).decode()
    return f"data:image/{format.lower()};base64,{img_str}"

class OCRService:
    _instance = None
    _process = None
    _task_queue = None
    _result_queue = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super(OCRService, cls).__new__(cls)
            cls._instance._initialized = False
        elif cls._instance._process and not cls._instance._process.is_alive():
            # 如果进程已死，重置实例
            logger.warning("检测到OCR服务进程已死，重置实例")
            cls._instance._initialized = False
            
        return cls._instance

    def __init__(self, model_name="prithivMLmods/Qwen2-VL-OCR-2B-Instruct"):
        if self._initialized:
            return
        
        logger.info("正在初始化本地OCR服务...")
        self.model_name = os.getenv("OCR_MODEL_NAME", model_name)
        self._task_queue = Queue()
        self._result_queue = Queue()
        self._recognition_lock = threading.Lock()  # 添加线程锁
        
        self.start_service()
        atexit.register(self.stop_service)
        self._initialized = True

    def recognize(self, image: Image.Image, prompt: str) -> str:
        # 使用线程锁确保同时只有一个识别请求被处理
        with self._recognition_lock:
            task_id = str(uuid.uuid4())
            
            try:
                # 检查进程状态
                if not self._process or not self._process.is_alive():
                    logger.warning("进程已停止，重新启动服务")
                    self.start_service()
                
                # 直接在内存中将图片转为Base64 URI
                image_uri = _convert_image_to_base64_uri(image)
                
                self._task_queue.put((task_id, image_uri, prompt))

                # 等待结果，设置120秒超时
                res_id, result_text = self._result_queue.get(timeout=120)
                
                if res_id != task_id:
                    logger.error(f"任务ID不匹配！预期: {task_id}, 收到: {res_id}")
                    return f"错误：任务ID不匹配"

                # 任务完成后进行状态检查
                self._post_task_cleanup()
                
                return result_text

            except Exception as e:
                logger.error(f"OCR识别服务出错: {e}")
                
                # 检查进程状态
                process_alive = self._process and self._process.is_alive()
                if not process_alive:
                    logger.error("OCR工作进程已死，尝试重启")
                    self.start_service()
                    
                return f"识别服务发生错误: {e}"

    def stop_service(self):
        if self._process and self._process.is_alive():
            logger.info("停止OCR服务工作进程")
            self._task_queue.put(None)
            self._process.join(timeout=10)
            if self._process.is_alive():
                logger.warning("工作进程强制终止")
                self._process.terminate()
        self._process = None

    def start_service(self):
        if self._process and self._process.is_alive():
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
    获取OCR服务实例，优先使用SessionManager的缓存
    
    Args:
        **kwargs: 传递给OCRService的参数
        
    Returns:
        OCRService: OCR服务实例
    """
    try:
        from utils.session_manager import SessionManager
        return SessionManager.get_cached_ocr_service(**kwargs)
    except ImportError:
        # 如果不在Streamlit环境中，使用传统的单例模式
        return OCRService(**kwargs) 