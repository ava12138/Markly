"""
OCR Worker Process (local)
"""
import logging
import time
import os
from multiprocessing import Queue
import torch
import gc
from PIL import Image
from tqdm import tqdm

# 设置环境变量以避免tokenizers并行警告
os.environ["TOKENIZERS_PARALLELISM"] = "false"
import os
os.environ["TRANSFORMERS_VERBOSITY"] = "error"  # 只显示错误级别的日志

from transformers import AutoTokenizer, AutoProcessor, AutoModelForImageTextToText
from utils.image_utils import base64_to_image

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

    def _decode_base64_image(self, image_uri: str) -> Image.Image:
        """
        从base64 URI解码图片 - 使用统一工具函数
        """
        return base64_to_image(image_uri)
    
    def _recognize_image(self, image_uri: str, prompt: str) -> str:
        """
        统一的图像识别方法，支持所有模型
        """
        # 解码图片
        image = self._decode_base64_image(image_uri)
        
        # 确保是RGB模式
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        # 尝试两种消息格式，优先使用更通用的格式
        try:
            # 格式1：系统消息 + 用户消息（适用于大多数模型）
            messages = [
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": [
                    {"type": "image", "image": image},
                    {"type": "text", "text": prompt},
                ]},
            ]
            
            # 应用聊天模板
            text = self.processor.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
            
        except Exception as e:
            logger.warning(f"[Worker] 第一种消息格式失败，尝试第二种格式: {e}")
            # 格式2：传统格式（向后兼容）
            messages = [{"role": "user", "content": [{"type": "image", "url": image_uri}, {"type": "text", "text": prompt}]}]
            text = self.processor.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
        
        # 处理输入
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
                # 移除temperature参数，因为与do_sample=False冲突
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
            tqdm.write("[Worker] ❌ 模型未能成功加载，工作进程无法启动")
            return

        tqdm.write("[Worker] ✅ OCR工作进程已启动")
        task_count = 0
        last_cleanup_time = time.time()
        cleanup_interval = 30
        
        # 使用tqdm创建进度条，显示已处理的任务数
        pbar = tqdm(desc="OCR任务处理", unit="任务", dynamic_ncols=True)
        
        try:
            while True:
                try:
                    task = self.task_queue.get()
                    if task is None:
                        tqdm.write("[Worker] 🔄 收到停止信号，正在关闭")
                        break

                    task_id, image_uri, prompt = task
                    task_count += 1

                    try:
                        # 更新进度条描述
                        pbar.set_description(f"OCR任务处理 (任务ID: {task_id[:8]}...)")
                        
                        # 使用 tqdm.write() 而不是 logger.info()
                        # tqdm.write(f"[Worker] 🔍 开始识别任务 {task_id}")
                        
                        parsed_text = self._recognize_image(image_uri, prompt)
                        self.result_queue.put((task_id, parsed_text))
                        
                        # 更新进度条
                        pbar.update(1)
                        pbar.set_postfix({"状态": "✅成功", "累计": task_count})
                        
                    except Exception as recognition_error:
                        # 使用 tqdm.write() 输出错误，不会打断进度条
                        tqdm.write(f"[Worker] ❌ 任务 {task_id} 识别失败: {recognition_error}")
                        self.result_queue.put((task_id, f"识别过程发生错误: {recognition_error}"))
                        
                        # 更新进度条状态
                        pbar.set_postfix({"状态": "❌失败", "累计": task_count})

                    # 显存清理
                    current_time = time.time()
                    if current_time - last_cleanup_time > cleanup_interval:
                        try:
                            if torch.cuda.is_available():
                                torch.cuda.empty_cache()
                            gc.collect()
                            last_cleanup_time = current_time
                            # 使用 tqdm.write() 而不是 logger.debug()
                            # tqdm.write(f"[Worker] 🧹 定期显存清理完成 (任务计数: {task_count})")
                            pbar.set_postfix({"状态": "🧹清理", "累计": task_count})
                        except Exception as memory_error:
                            tqdm.write(f"[Worker] ⚠️ 内存清理警告: {memory_error}")

                except Exception as e:
                    tqdm.write(f"[Worker] ❌ 处理任务时发生错误: {e}")
                    if 'task_id' in locals():
                        try:
                            self.result_queue.put((task_id, f"工作进程发生错误: {e}"))
                        except Exception as queue_error:
                            tqdm.write(f"[Worker] ❌ 无法将错误结果放入队列: {queue_error}")
                            break
        
        finally:
            # 关闭进度条
            pbar.close()
            
            # 最终清理和总结
            try:
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                gc.collect()
                tqdm.write(f"[Worker] ✅ 工作进程已停止，共处理了 {task_count} 个任务，最终清理完成")
            except Exception as final_cleanup_error:
                tqdm.write(f"[Worker] ⚠️ 最终清理时出现警告: {final_cleanup_error}")
            
            tqdm.write(f"[Worker] 🏁 工作进程已停止，共处理了 {task_count} 个任务")


def start_worker(model_name: str, task_queue: Queue, result_queue: Queue):
    """
    作为新进程入口的函数。
    """
    worker = OCRWorker(model_name, task_queue, result_queue)
    worker.run() 