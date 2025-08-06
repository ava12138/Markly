"""
OCR Worker Process (local)
"""
import logging
import time
import os
import uuid
import gc
import torch
from multiprocessing import Process, Queue
from PIL import Image
from typing import List

# 设置环境变量以避免tokenizers并行警告
os.environ["TOKENIZERS_PARALLELISM"] = "false"
import os
os.environ["TRANSFORMERS_VERBOSITY"] = "error"  # 只显示错误级别的日志

from transformers import AutoTokenizer, AutoProcessor, AutoModelForImageTextToText

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class OCRWorker:
    """
    一个在独立进程中运行的OCR工作器，负责加载模型并处理识别任务。
    使用标准transformers方法统一处理所有OCR模型。
    """
    def __init__(self, model_name: str, task_queue: Queue, result_queue: Queue):
        self.model_name = model_name
        self.task_queue = task_queue
        self.result_queue = result_queue
        
        # 初始化模型组件
        self.model = None
        self.processor = None
        self.tokenizer = None
        
        self._load_model()

    def _load_model(self):
        """使用标准transformers方法加载OCR模型到当前进程的内存和GPU中"""
        try:
            logger.info(f"[Worker] 加载OCR模型: {self.model_name}")
            start_time = time.time()
            
            device_map = "auto" if torch.cuda.is_available() else "cpu"
            
            # 尝试使用flash_attention_2优化（如果支持）
            try:
                self.model = AutoModelForImageTextToText.from_pretrained(
                    self.model_name,
                    torch_dtype="auto",
                    device_map=device_map,
                    trust_remote_code=True,
                    attn_implementation="flash_attention_2"
                )
            except Exception as e:
                logger.debug(f"[Worker] flash_attention_2不可用，使用标准实现: {e}")
                self.model = AutoModelForImageTextToText.from_pretrained(
                    self.model_name,
                    torch_dtype="auto",
                    device_map=device_map,
                    trust_remote_code=True
                )
            
            self.model.eval()
            self.tokenizer = AutoTokenizer.from_pretrained(self.model_name)
            self.processor = AutoProcessor.from_pretrained(self.model_name)
            
            end_time = time.time()
            logger.info(f"[Worker] 模型加载成功，耗时: {end_time - start_time:.2f}秒")
                    
        except Exception as e:
            logger.error(f"[Worker] 模型加载失败: {e}", exc_info=True)
            self.model = None
            self.processor = None
            self.tokenizer = None

    def _recognize_image(self, image: Image.Image, prompt: str) -> str:
        """
        统一的图像识别方法，支持所有模型
        """
        # 确保是RGB模式
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        # 符合DeepSeek官方建议，不使用system message，所有指令都在user prompt中
        messages = [
            {"role": "user", "content": [
                {"type": "image"},
                {"type": "text", "text": prompt},
            ]},
        ]
        text = self.processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        # 关键：图片通过images参数传递
        inputs = self.processor(
            text=[text], 
            images=[image], 
            padding=True, 
            return_tensors="pt"
        )
        inputs = inputs.to(self.model.device)
        
        # 生成结果
        with torch.no_grad():
            output_ids = self.model.generate(
                **inputs, 
                max_new_tokens=4096, 
                do_sample=False,  # 使用贪婪搜索，确保输出确定性
            )
            generated_ids = [
                output_ids[len(input_ids):] 
                for input_ids, output_ids in zip(inputs.input_ids, output_ids)
            ]
            
            output_text = self.processor.batch_decode(
                generated_ids, 
                skip_special_tokens=True, 
                clean_up_tokenization_spaces=True
            )
        
        # 解析结果
        result_text = output_text[0] if output_text else ""
        return self._parse_result(result_text)
    
    def _recognize_image_batch(self, images: List[Image.Image], prompts: List[str]) -> List[str]:
        """
        批量图像识别方法，支持一次处理多张图片
        """
        if not images or not prompts:
            return []
        
        # 确保所有图片都是RGB模式
        processed_images = []
        for image in images:
            if image.mode != 'RGB':
                image = image.convert('RGB')
            processed_images.append(image)
        
        # 构建批量输入
        messages_list = []
        for prompt in prompts:
            messages = [
                {"role": "user", "content": [
                    {"type": "image"},
                    {"type": "text", "text": prompt},
                ]},
            ]
            text = self.processor.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
            messages_list.append(text)
        
        # 批量处理
        inputs = self.processor(
            text=messages_list, 
            images=processed_images, 
            padding=True, 
            return_tensors="pt"
        )
        inputs = inputs.to(self.model.device)
        
        # 批量生成结果
        with torch.no_grad():
            output_ids = self.model.generate(
                **inputs, 
                max_new_tokens=4096, 
                do_sample=False,
            )
            generated_ids = [
                output_ids[i][len(inputs.input_ids[i]):] 
                for i in range(len(output_ids))
            ]
            
            output_texts = self.processor.batch_decode(
                generated_ids, 
                skip_special_tokens=True, 
                clean_up_tokenization_spaces=True
            )
        
        # 解析所有结果
        results = []
        for output_text in output_texts:
            result_text = output_text if output_text else ""
            results.append(self._parse_result(result_text))
        
        return results
    
    def _parse_result(self, result_text: str) -> str:
        """
        解析模型返回的文本结果
        """
        try:
            if not result_text:
                return "未能从模型结果中解析出有效文本。"
            
            # 清理常见的模型输出格式标记
            result_text = result_text.replace('<|im_end|>', '').strip()
            
            # 如果包含assistant标记，提取assistant部分
            if "assistant\n" in result_text:
                assistant_part = result_text.split("assistant\n")
                if len(assistant_part) > 1:
                    return assistant_part[1].strip()
            
            return result_text.strip()
            
        except Exception as e:
            logger.error(f"[Worker] 解析OCR结果时出错: {e}", exc_info=True)
            return "解析模型返回结果时出错。"
        
    def run(self):
        """启动工作循环，持续从任务队列获取任务并处理"""
        if not self.model:
            logger.info("[Worker] ❌ 模型未能成功加载，工作进程无法启动")
            return

        logger.info("[Worker] ✅ OCR工作进程已启动")
        task_count = 0
        last_cleanup_time = time.time()
        cleanup_interval = 30

        try:
            while True:
                try:
                    task = self.task_queue.get()
                    if task is None:
                        logger.info("[Worker] 🔄 收到停止信号，正在关闭")
                        break

                    task_id, image_data, prompt_data = task
                    task_count += 1

                    # 判断是单张图片还是批量图片
                    if isinstance(image_data, Image.Image):
                        # 单张图片处理
                        logger.info(f"[Worker] 处理单张图片任务: {task_id[:8]}...")
                        parsed_text = self._recognize_image(image_data, prompt_data)
                        self.result_queue.put((task_id, parsed_text))
                    else:
                        # 批量图片处理
                        images = image_data
                        prompts = prompt_data
                        logger.info(f"[Worker] 处理批量图片任务: {task_id[:8]}..., 数量: {len(images)}")
                        parsed_texts = self._recognize_image_batch(images, prompts)
                        self.result_queue.put((task_id, parsed_texts))
                        
                except Exception as recognition_error:
                    logger.error(f"[Worker] ❌ 任务 {task_id} 识别失败: {recognition_error}")
                    if isinstance(image_data, Image.Image):
                        self.result_queue.put((task_id, f"识别过程发生错误: {recognition_error}"))
                    else:
                        self.result_queue.put((task_id, [f"识别过程发生错误: {recognition_error}"] * len(image_data)))
                
                current_time = time.time()
                if current_time - last_cleanup_time > cleanup_interval:
                    try:
                        if torch.cuda.is_available():
                            torch.cuda.empty_cache()
                        gc.collect()
                        last_cleanup_time = current_time
                        logger.debug(f"[Worker] 🧹 内存清理完成，已处理 {task_count} 个任务")
                    except Exception as memory_error:
                        logger.warning(f"[Worker] ⚠️ 内存清理警告: {memory_error}")
        finally:
            try:
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                gc.collect()
                logger.info(f"[Worker] ✅ 工作进程已停止，共处理了 {task_count} 个任务，最终清理完成")
            except Exception as final_cleanup_error:
                logger.warning(f"[Worker] ⚠️ 最终清理时出现警告: {final_cleanup_error}")
            logger.info(f"[Worker] 🏁 工作进程已停止，共处理了 {task_count} 个任务")


def start_worker(model_name: str, task_queue: Queue, result_queue: Queue):
    """
    作为新进程入口的函数。
    """
    worker = OCRWorker(model_name, task_queue, result_queue)
    worker.run() 