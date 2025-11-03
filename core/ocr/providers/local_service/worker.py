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

from utils.image_utils import preprocess_image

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
        优化CUDA缓存清理：每张图片处理后立即清理
        """
        # 对单张图片也进行预处理
        preprocessed_image = preprocess_image(image, max_size=1024)
        if preprocessed_image is None:
            logger.warning("[Worker] 单张图片预处理失败，使用原图")
            preprocessed_image = image
        
        # 确保是RGB模式
        if preprocessed_image.mode != 'RGB':
            preprocessed_image = preprocessed_image.convert('RGB')
        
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
            images=[preprocessed_image], 
            padding=True, 
            return_tensors="pt"
        )
        inputs = inputs.to(self.model.device)
        
        # 生成结果
        with torch.no_grad():
            output_ids = self.model.generate(
                **inputs, 
                max_new_tokens=1024, 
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
        result = self._parse_result(result_text)
        
        # 单张图片处理完成后立即清理CUDA缓存和中间变量
        try:
            # 清理局部变量中的张量
            del inputs
            del output_ids
            del generated_ids
            
            # 强制清理CUDA缓存
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            gc.collect()
            
            logger.debug(f"[Worker] 🧹 单张图片处理后CUDA缓存清理完成")
        except Exception as cleanup_error:
            logger.warning(f"[Worker] ⚠️ 单张图片处理后清理警告: {cleanup_error}")
        
        return result
    
    def _recognize_image_batch(self, images: List[Image.Image], prompts: List[str]) -> List[str]:
        """
        批量图像识别方法，支持一次处理多张图片
        在批处理前对图片进行预处理缩放以避免显存爆炸
        增加成功/失败计数和时间统计
        优化CUDA缓存清理：每批完成后立即清理
        """
        if not images or not prompts:
            return []
        
        batch_start_time = time.time()
        total_images = len(images)
        success_count = 0
        failed_count = 0
        
        logger.info(f"[Worker] 🚀 开始批量OCR识别，共 {total_images} 张图片")
                   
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
        
        try:
            # 批量处理
            inputs = self.processor(
                text=messages_list, 
                images=images, 
                padding=True, 
                return_tensors="pt"
            )
            inputs = inputs.to(self.model.device)
            
            # 批量生成结果
            with torch.no_grad():
                output_ids = self.model.generate(
                    **inputs, 
                    max_new_tokens=1024, 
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
                parsed_result = self._parse_result(result_text)
                results.append(parsed_result)
                
                # 统计成功/失败
                if parsed_result and not parsed_result.startswith("识别过程发生错误") and not parsed_result.startswith("解析模型返回结果时出错"):
                    success_count += 1
                else:
                    failed_count += 1
                    
        except Exception as e:
            logger.error(f"[Worker] 批量处理失败，回退到单张处理: {e}")
            results = self._fallback_to_single_processing(images, prompts)
            # 统计成功/失败
            for result in results:
                if result and not result.startswith("单张图片处理失败"):
                    success_count += 1
                else:
                    failed_count += 1
        
        # 批处理完成后立即清理CUDA缓存和中间变量
        try:
            # 清理局部变量中的张量
            if 'inputs' in locals():
                del inputs
            if 'output_ids' in locals():
                del output_ids
            if 'generated_ids' in locals():
                del generated_ids
            
            # 强制清理CUDA缓存
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            gc.collect()
            
            logger.debug(f"[Worker] 🧹 批处理后CUDA缓存清理完成")
        except Exception as cleanup_error:
            logger.warning(f"[Worker] ⚠️ 批处理后清理警告: {cleanup_error}")
        
        # 计算批次统计信息
        batch_end_time = time.time()
        batch_duration = batch_end_time - batch_start_time
        
        # 显示批次完成统计（参考grader的格式）
        logger.info(f"[Worker] ✅ 批量OCR识别完成 - 成功: {success_count}, 失败: {failed_count}, 总计: {total_images}, 耗时: {batch_duration:.2f}秒")
        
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
    
    def _process_images_in_chunks(self, images: List[Image.Image], prompts: List[str], chunk_size: int) -> List[str]:
        """
        分块处理图片，避免显存不足
        
        Args:
            images: 图片列表
            prompts: 提示词列表
            chunk_size: 每块的大小
            
        Returns:
            识别结果列表
        """
        results = []
        total_chunks = (len(images) + chunk_size - 1) // chunk_size
        success_count = 0
        failed_count = 0
        
        for i in range(0, len(images), chunk_size):
            chunk_images = images[i:i + chunk_size]
            chunk_prompts = prompts[i:i + chunk_size]
            chunk_num = i // chunk_size + 1
            
            logger.info(f"[Worker] 处理分块 {chunk_num}/{total_chunks}, 大小: {len(chunk_images)}")
            
            try:
                chunk_results = self._process_batch_chunk(chunk_images, chunk_prompts)
                results.extend(chunk_results)
                
                # 统计当前分块的成功/失败数
                for result in chunk_results:
                    if result and not result.startswith("处理失败") and not result.startswith("单张图片处理失败"):
                        success_count += 1
                    else:
                        failed_count += 1
                
                # 分块间清理显存
                torch.cuda.empty_cache()
                gc.collect()
                
            except Exception as e:
                logger.error(f"[Worker] 分块 {chunk_num} 处理失败: {e}")
                # 降级到单张处理
                chunk_results = self._fallback_to_single_processing(chunk_images, chunk_prompts)
                results.extend(chunk_results)
                
                # 统计降级处理的成功/失败数
                for result in chunk_results:
                    if result and not result.startswith("处理失败") and not result.startswith("单张图片处理失败"):
                        success_count += 1
                    else:
                        failed_count += 1
        
        # 记录分块处理的总体统计
        logger.info(f"[Worker] 分块处理完成 - 成功: {success_count}, 失败: {failed_count}, 总计: {len(images)}")
        
        return results
    
    def _process_batch_chunk(self, images: List[Image.Image], prompts: List[str]) -> List[str]:
        """
        处理单个批次块，不包含统计信息（避免重复统计）
        优化CUDA缓存清理：每个chunk完成后立即清理
        
        Args:
            images: 图片列表
            prompts: 提示词列表
            
        Returns:
            识别结果列表
        """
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
            images=images, 
            padding=True, 
            return_tensors="pt"
        )
        inputs = inputs.to(self.model.device)
        
        # 批量生成结果
        with torch.no_grad():
            output_ids = self.model.generate(
                **inputs, 
                max_new_tokens=1024, 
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
        
        # chunk处理完成后立即清理CUDA缓存和中间变量
        try:
            # 清理局部变量中的张量
            del inputs
            del output_ids
            del generated_ids
            
            # 强制清理CUDA缓存
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            gc.collect()
            
            logger.debug(f"[Worker] 🧹 chunk处理后CUDA缓存清理完成")
        except Exception as cleanup_error:
            logger.warning(f"[Worker] ⚠️ chunk处理后清理警告: {cleanup_error}")
        
        return results
    
    def _fallback_to_single_processing(self, images: List[Image.Image], prompts: List[str]) -> List[str]:
        """
        降级到单张图片处理，用于批处理失败时的兜底方案
        
        Args:
            images: 图片列表
            prompts: 提示词列表
            
        Returns:
            识别结果列表
        """
        results = []
        success_count = 0
        failed_count = 0
        logger.info(f"[Worker] 降级到单张处理模式，共 {len(images)} 张图片")
        
        for i, (image, prompt) in enumerate(zip(images, prompts)):
            try:
                result = self._recognize_image(image, prompt)
                results.append(result)
                
                # 统计成功/失败
                if result and not result.startswith("处理失败"):
                    success_count += 1
                else:
                    failed_count += 1
                
                # 每处理5张图片清理一次显存
                if (i + 1) % 5 == 0:
                    torch.cuda.empty_cache()
                    gc.collect()
                    logger.debug(f"[Worker] 单张处理进度: {i + 1}/{len(images)}")
                    
            except Exception as e:
                logger.error(f"[Worker] 单张图片 {i} 处理失败: {e}")
                results.append(f"单张图片处理失败: {e}")
                failed_count += 1
        
        # 记录单张处理的统计信息
        logger.info(f"[Worker] 单张处理完成 - 成功: {success_count}, 失败: {failed_count}, 总计: {len(images)}")
        
        return results
        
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
                    
                    # 记录任务开始时间
                    task_start_time = time.time()

                    # 判断是单张图片还是批量图片
                    if isinstance(image_data, Image.Image):
                        # 单张图片处理
                        logger.info(f"[Worker] 处理单张图片任务: {task_id[:8]}...")
                        parsed_text = self._recognize_image(image_data, prompt_data)
                        self.result_queue.put((task_id, parsed_text))
                        
                        # 单张图片完成统计
                        task_duration = time.time() - task_start_time
                        success = 1 if parsed_text and not parsed_text.startswith("识别过程发生错误") else 0
                        failed = 1 - success
                        logger.info(f"[Worker] ✅ 单张OCR完成 - 成功: {success}, 失败: {failed}, 耗时: {task_duration:.2f}秒")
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
                        # 失败统计
                        task_duration = time.time() - task_start_time
                        logger.info(f"[Worker] ❌ 单张OCR失败 - 成功: 0, 失败: 1, 耗时: {task_duration:.2f}秒")
                    else:
                        error_results = [f"识别过程发生错误: {recognition_error}"] * len(image_data)
                        self.result_queue.put((task_id, error_results))
                        # 批量失败统计
                        task_duration = time.time() - task_start_time
                        logger.info(f"[Worker] ❌ 批量OCR失败 - 成功: 0, 失败: {len(image_data)}, 总计: {len(image_data)}, 耗时: {task_duration:.2f}秒")
                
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