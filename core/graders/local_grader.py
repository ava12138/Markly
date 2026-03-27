from __future__ import annotations
"""
使用本地Transformer大模型进行阅卷的实现。

对齐 API 阅卷器的调用流程：
- 使用 GraderPrompts 构建提示词
- 先处理填空题与空答案的快速路径
- 生成 JSON 响应并解析为 (score, rationale)
"""
import os
import logging
import gc
import time
from dotenv import load_dotenv
from typing import List, Tuple, Dict, Any, Optional
import re
import json

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from utils.text_utils import (
    simple_answer_match,
    is_blank_answer,
    clean_recognition_text_for_matching,
)
from schemas import Question
from core.prompts import GraderPrompts
from .base import BaseGrader

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)
load_dotenv()


class LocalGrader(BaseGrader):
    """
    通过加载本地大模型进行阅卷的实现（Transformers）。

    与 APIGrader 保持一致的评分流程和返回结构。
    """

    def __init__(
        self,
        model_name: Optional[str] = None,
        device_map: str = "auto",
        max_new_tokens: Optional[int] = None,
    ):
        # 模型配置
        self.model_name = model_name or os.getenv("GRADE_LOCAL_MODEL_NAME", "Qwen2.5-7B-Instruct")
        self.device_map = device_map
        self.max_new_tokens = max_new_tokens or int(os.getenv("GRADE_MAX_NEW_TOKENS", "1024"))
        self.input_max_length = int(os.getenv("GRADE_INPUT_MAX_LENGTH", "2048"))
        # 温度统一从环境变量读取（适用于所有题型）
        self.temperature = float(os.getenv("GRADE_TEMPERATURE", "0.7"))
        # 采样参数（仅在启用采样时生效）
        self.top_p = float(os.getenv("GRADE_TOP_P", "0.8"))
        self.top_k = int(os.getenv("GRADE_TOP_K", "20"))
        # 某些模型（如Qwen系列）支持 min_p；若不支持会自动回退
        self.min_p = float(os.getenv("GRADE_MIN_P", "0.0"))
        self.repetition_penalty = float(os.getenv("GRADE_REPETITION_PENALTY", "1.05"))
        logger.info(f"本地阅卷器参数: top_p={self.top_p}, top_k={self.top_k}, min_p={self.min_p}, temperature={self.temperature}, max_new_tokens={self.max_new_tokens}")
        
        # 缓存system_prompt，避免重复获取
        self.system_prompt = GraderPrompts.get_system_prompt()
                
        # 运行时对象
        self.model = None
        self.tokenizer = None
        
        self._load_model()
        
        logger.info(f"本地阅卷器已初始化，模型: {self.model_name}")

    def _load_model(self):
        """使用 transformers 加载本地CausalLM模型和分词器。"""
        try:
            logger.info(f"正在加载本地阅卷模型: {self.model_name}")
            # 首选使用更快的注意力实现（如支持）
            attn_impl = "flash_attention_2"
            try:
                self.model = AutoModelForCausalLM.from_pretrained(
                    self.model_name,
                    torch_dtype="auto",
                    device_map=self.device_map,
                    trust_remote_code=True,
                    attn_implementation=attn_impl,
                )
            except Exception as e:
                logger.debug(f"{attn_impl} 不可用，回退到标准实现: {e}")
                self.model = AutoModelForCausalLM.from_pretrained(
                    self.model_name,
                    torch_dtype="auto",
                    device_map=self.device_map,
                    trust_remote_code=True,
                )

            self.model.eval()
            self.tokenizer = AutoTokenizer.from_pretrained(self.model_name, trust_remote_code=True)
            # 固定截断与填充策略
            try:
                self.tokenizer.truncation_side = "left"
                self.tokenizer.padding_side = "right"
            except Exception:
                pass
        except Exception as e:
            logger.error(f"本地阅卷模型加载失败: {e}", exc_info=True)
            raise

    def _initialize_template_cache(self):
        """
        保留占位以兼容旧接口，不再预缓存模板，改为标准messages构造。
        """
        return

    def _get_formatted_text(self, prompt: str) -> str:
        """
        标准构造：直接使用messages并通过apply_chat_template生成输入文本。
        """
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": prompt},
        ]
        return self.tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )

    def _strip_echo(self, output_text: str, input_text: str) -> str:
        s = (output_text or "").strip()
        if not s:
            return ""
        inp = input_text or ""
        candidates = [inp, inp[-1024:], inp[-512:], inp[-256:], inp[-128:], inp[-64:]]
        for c in candidates:
            if c and s.startswith(c):
                s = s[len(c):].lstrip()
                break
        prefixes = ["assistant:", "Assistant:", "助手：", "回复：", "答复：", "回应：", "回答："]
        for p in prefixes:
            if s.lower().startswith(p.lower()):
                s = s[len(p):].lstrip()
                break
        s = s.replace("<|im_end|>", "").strip()
        return s

    def _build_prompt(self, question: Question, student_answer: str) -> str:
        return GraderPrompts.get_prompt(question, student_answer)

    def _generate_and_parse(self, prompt: str, temperature: float, max_score: float) -> Tuple[float, str]:
        """
        构建chat输入，调用本地模型生成，并解析为 (score, rationale)。
        """
        try:
            # 标准messages构造 → 文本 → 带截断的tokenization
            messages = [
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": prompt},
            ]
            text = self.tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
            )
            inputs = self.tokenizer(
                text,
                truncation=True,
                max_length=self.input_max_length,
                return_tensors="pt",
            )
            inputs = {k: v.to(self.model.device) for k, v in inputs.items()}

            # 当 temperature > 0 时启用采样
            do_sample = bool(temperature and temperature > 0.0)
            with torch.no_grad():
                gen_kwargs = {
                    "max_new_tokens": self.max_new_tokens,
                    "do_sample": do_sample,
                }
                if do_sample:
                    # 仅在采样时传入相关参数
                    gen_kwargs.update({
                        "temperature": float(temperature),
                        "top_p": self.top_p,
                        "top_k": self.top_k,
                        "repetition_penalty": self.repetition_penalty,
                    })
                    # 尝试传入 min_p；若模型不支持，将优雅回退
                    try:
                        output_ids = self.model.generate(
                            **inputs,
                            **gen_kwargs,
                            min_p=self.min_p,
                            pad_token_id=self.tokenizer.eos_token_id,
                            eos_token_id=self.tokenizer.eos_token_id,
                        )
                    except TypeError:
                        logger.debug("min_p 不被当前模型的 generate 接口支持，已跳过该参数。")
                        output_ids = self.model.generate(
                            **inputs,
                            **gen_kwargs,
                            pad_token_id=self.tokenizer.eos_token_id,
                            eos_token_id=self.tokenizer.eos_token_id,
                        )
                else:
                    output_ids = self.model.generate(
                        **inputs,
                        **gen_kwargs,
                        pad_token_id=self.tokenizer.eos_token_id,
                        eos_token_id=self.tokenizer.eos_token_id,
                    )

            # 仅取生成的新增token对应文本
            gen_ids = output_ids[0][inputs["input_ids"].shape[1]:]
            output_text = self.tokenizer.decode(gen_ids, skip_special_tokens=True)
            output_text = self._strip_echo(output_text, text)

            # 显式删除张量引用，释放GPU显存
            try:
                del inputs, output_ids, gen_ids
            except:
                pass
            
            # 强制清理CUDA缓存和垃圾回收
            torch.cuda.empty_cache()
            gc.collect()

            # 更宽松的解析为 (score, rationale)
            return self._parse_score_and_rationale(output_text, max_score)
        except Exception as e:
            logger.error(f"本地模型生成或解析失败: {e}", exc_info=True)
            raise

    def grade_single(
        self,
        questions: List[Question],
        student_answers: List[str],
        on_progress: callable = None,
        task_id: Optional[str] = None,
    ) -> List[Tuple[int, float, str]]:
        """逐题调用本地模型进行评分，流程与 APIGrader 对齐。"""
        # 开始计时和统计
        start_time = time.time()
        results: List[Tuple[int, float, str]] = []
        total = len(questions)
        success_count = 0
        failed_count = 0
        
        logger.info(f"开始本地单题评分: 共 {total} 道题")
        
        for i, (question, st_answer) in enumerate(zip(questions, student_answers)):
            logger.info(f"[Local] 正在阅卷题目 {question.id} ({i+1}/{total})...")
            try:
                if question.question_type == "fill_blank":
                    cleaned = clean_recognition_text_for_matching(st_answer, question.id)
                    score, rationale = self._grade_fill_blank(question, cleaned)
                else:
                    if is_blank_answer(st_answer):
                        score, rationale = 0.0, "学生未作答或答案为空"
                    else:
                        prompt = self._build_prompt(question, st_answer)
                        temp = self.temperature if question.question_type == "subjective" else 0.0
                        score, rationale = self._generate_and_parse(prompt, temp, question.score)
                         
                # 仅记录最终写入的分数与理由
                logger.info(f"题目{question.id}分数{score}，理由{rationale}")
                results.append((question.id, score, rationale))
                success_count += 1
            except Exception as e:
                results.append((question.id, 0.0, f"阅卷失败: {e}"))
                failed_count += 1

            if on_progress:
                on_progress((i + 1) / total, f"已完成 {i+1}/{total} 题")

        # 计算总耗时并记录统计信息
        end_time = time.time()
        duration = end_time - start_time
        
        logger.info(f"本地单题评分完成! 总计: {total} 道题, 成功: {success_count}, 失败: {failed_count}, 耗时: {duration:.2f}秒")
        
        return results

    def grade_batch_concurrent(
        self,
        questions: List[Question],
        student_answers: List[str],
        on_progress: callable = None,
        task_id: Optional[str] = None,
    ) -> List[Tuple[int, float, str]]:
        """批量张量级本地评分（单次/分批 generate），与 APIGrader 接口保持一致。

        说明：
        - 保留填空题与空答案的快速路径；
        - 对需要调用大模型的题目，按是否采样（主观题/客观题）分两组；
        - 每组按照 batch_size 分片，使用一次 generate 处理多个输入；
        - 保证输出顺序与输入一致，并在过程中回调进度。
        """
        # 开始计时和统计
        start_time = time.time()
        total = len(questions)
        batch_size = int(os.getenv("GRADE_BATCH_SIZE", "8"))
        results: List[Tuple[int, float, str] | None] = [None] * total
        
        # 统计变量
        success_count = 0
        failed_count = 0
        
        logger.info(f"开始本地批量评分: 共 {total} 道题，批次大小: {batch_size}")

        # 预处理：将无需调用模型的题目准备为并行任务；其余题目准备文本输入
        subjective_indices: List[int] = []
        subjective_texts: List[str] = []
        subjective_qids: List[int] = []
        subjective_max_scores: List[float] = []
        fill_indices: List[int] = []
        fill_questions: List[Question] = []
        fill_answers: List[str] = []

        finished = 0

        for i, (question, st_answer) in enumerate(zip(questions, student_answers)):
            try:
                if question.question_type == "fill_blank":
                    fill_indices.append(i)
                    fill_questions.append(question)
                    fill_answers.append(st_answer)
                    continue

                if is_blank_answer(st_answer):
                    results[i] = (question.id, 0.0, "学生未作答或答案为空")
                    success_count += 1  # 空答案也算成功处理
                    finished += 1
                    if on_progress:
                        on_progress(finished / total, f"已完成 {finished}/{total} 题")
                    continue

                # 标准messages构造与预编码
                prompt = self._build_prompt(question, st_answer)
                messages = [
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": prompt},
                ]

                # 只有主观题需要调用模型生成
                if question.question_type == "subjective":
                    subjective_indices.append(i)
                    # 将messages转换为文本，后续统一批量tokenize+pad
                    text = self.tokenizer.apply_chat_template(
                        messages,
                        tokenize=False,
                        add_generation_prompt=True,
                    )
                    subjective_texts.append(text)
                    subjective_qids.append(question.id)
                    subjective_max_scores.append(question.score)
                else:
                    # 非主观题（目前只有fill_blank）不应该到达这里，记录错误
                    logger.error(f"题目 {question.id} 类型为 {question.question_type}，不应进入模型生成分支")
                    results[i] = (question.id, 0.0, f"题目类型错误: {question.question_type}")
                    failed_count += 1
                    finished += 1
                    if on_progress:
                        on_progress(finished / total, f"已完成 {finished}/{total} 题")
            except Exception as e:
                results[i] = (question.id, 0.0, f"阅卷失败: {e}")
                failed_count += 1
                finished += 1
                if on_progress:
                    on_progress(finished / total, f"已完成 {finished}/{total} 题")

        # 并行处理填空题评分
        if fill_indices:
            try:
                from concurrent.futures import ThreadPoolExecutor, as_completed
                concurrency = int(os.getenv("GRADE_CONCURRENCY", "8"))
                with ThreadPoolExecutor(max_workers=concurrency) as executor:
                    future_to_idx = {}
                    for idx, q, ans in zip(fill_indices, fill_questions, fill_answers):
                        cleaned = clean_recognition_text_for_matching(ans, q.id)
                        fut = executor.submit(self._grade_fill_blank, q, cleaned)
                        future_to_idx[fut] = idx
                    for fut in as_completed(future_to_idx):
                        i = future_to_idx[fut]
                        qid = questions[i].id
                        try:
                            score, rationale = fut.result()
                            results[i] = (qid, score, rationale)
                            success_count += 1
                        except Exception as e:
                            results[i] = (qid, 0.0, f"阅卷失败: {e}")
                            failed_count += 1
                        finished += 1
                        if on_progress:
                            on_progress(finished / total, f"已完成 {finished}/{total} 题")
            except Exception as e:
                # 并行失败回退为串行
                for idx, q, ans in zip(fill_indices, fill_questions, fill_answers):
                    try:
                        cleaned = clean_recognition_text_for_matching(ans, q.id)
                        score, rationale = self._grade_fill_blank(q, cleaned)
                        results[idx] = (q.id, score, rationale)
                        success_count += 1
                    except Exception as err:
                        results[idx] = (q.id, 0.0, f"阅卷失败: {err}")
                        failed_count += 1
                    finished += 1
                    if on_progress:
                        on_progress(finished / total, f"已完成 {finished}/{total} 题")

        state = {"finished": finished, "success_count": success_count, "failed_count": failed_count}
        self._run_batches(
            texts=subjective_texts,
            indices=subjective_indices,
            qids=subjective_qids,
            max_scores=subjective_max_scores,
            do_sample=True,
            temperature=self.temperature,
            batch_size=batch_size,
            on_progress=on_progress,
            total=total,
            results=results,
            state=state,
        )
        finished, success_count, failed_count = state["finished"], state["success_count"], state["failed_count"]

        # 计算总耗时并记录统计信息
        end_time = time.time()
        duration = end_time - start_time
        
        logger.info(f"本地批量评分完成! 总计: {total} 道题, 成功: {success_count}, 失败: {failed_count}, 耗时: {duration:.2f}秒")

        return [r for r in results if r is not None]

    def _run_batches(
        self,
        texts: List[str],
        indices: List[int],
        qids: List[int],
        max_scores: List[float],
        do_sample: bool,
        temperature: float,
        batch_size: int,
        on_progress: Optional[callable],
        total: int,
        results: List[Tuple[int, float, str] | None],
        state: Dict[str, int],
    ) -> None:
        """
        批量生成与解析，按输入长度截取新增tokens并回填结果。
        """
        if not texts:
            return
        for start in range(0, len(texts), batch_size):
            end = start + batch_size
            chunk_texts = texts[start:end]
            chunk_indices = indices[start:end]
            chunk_qids = qids[start:end]
            chunk_max_scores = max_scores[start:end]

            try:
                inputs = self.tokenizer(
                    chunk_texts,
                    padding=True,
                    truncation=True,
                    max_length=self.input_max_length,
                    return_tensors="pt",
                )
                inputs = {k: v.to(self.model.device) for k, v in inputs.items()}

                gen_kwargs: Dict[str, Any] = {
                    "max_new_tokens": self.max_new_tokens,
                    "do_sample": do_sample,
                }
                if do_sample:
                    gen_kwargs.update({
                        "temperature": float(temperature),
                        "top_p": self.top_p,
                        "top_k": self.top_k,
                        "repetition_penalty": self.repetition_penalty,
                    })
                    # 防御性清理：确保不会与显式参数冲突
                    gen_kwargs.pop("pad_token_id", None)
                    gen_kwargs.pop("eos_token_id", None)

                with torch.no_grad():
                    try:
                        output_ids = self.model.generate(
                            **inputs,
                            **gen_kwargs,
                            min_p=self.min_p if do_sample else None,
                            pad_token_id=self.tokenizer.eos_token_id,
                            eos_token_id=self.tokenizer.eos_token_id,
                        )
                    except TypeError:
                        output_ids = self.model.generate(
                            **inputs,
                            **gen_kwargs,
                            pad_token_id=self.tokenizer.eos_token_id,
                            eos_token_id=self.tokenizer.eos_token_id,
                        )

                generated_ids = []
                attn = inputs.get("attention_mask")
                for i in range(output_ids.shape[0]):
                    if attn is not None:
                        input_len = int(attn[i].sum().item())
                    else:
                        input_len = inputs["input_ids"][i].shape[0]
                    gen_ids = output_ids[i][input_len:]
                    generated_ids.append(gen_ids)

                output_texts = self.tokenizer.batch_decode(
                    generated_ids,
                    skip_special_tokens=True,
                    clean_up_tokenization_spaces=True,
                )
                output_texts = [self._strip_echo(out_text, chunk_texts[j]) for j, out_text in enumerate(output_texts)]

                for j, out_text in enumerate(output_texts):
                    qid = chunk_qids[j]
                    max_s = float(chunk_max_scores[j])
                    try:
                        score, rationale = self._parse_score_and_rationale(out_text, max_s)
                        results[chunk_indices[j]] = (qid, score, rationale)
                        state["success_count"] += 1
                        truncated_rationale = rationale[:100] + "..." if len(rationale) > 100 else rationale
                        logger.info(f"✓ 题目 {qid} 评分完成: {score}分 - {truncated_rationale}")
                    except Exception as parse_err:
                        results[chunk_indices[j]] = (qid, 0.0, f"解析评分结果失败: {parse_err}")
                        state["failed_count"] += 1
                        logger.info(f"✗ 题目 {qid} 评分失败: {parse_err}")

            except Exception as batch_err:
                logger.error(f"Batch generation failed (batch size: {len(chunk_texts)}): {batch_err}", exc_info=True)
                for j in range(len(chunk_indices)):
                    results[chunk_indices[j]] = (chunk_qids[j], 0.0, f"批量生成失败: {batch_err}")
                    state["failed_count"] += 1

            finally:
                try:
                    del inputs, output_ids, generated_ids
                except:
                    pass
                torch.cuda.empty_cache()
                gc.collect()
                
                state["finished"] += len(chunk_indices)
                if on_progress:
                    done = state["finished"]
                    on_progress(done / total, f"已完成 {done}/{total} 题")

    def _grade_fill_blank(self, question: Question, student_answer: str) -> Tuple[float, str]:
        """填空题正则匹配评分（与 APIGrader 保持一致）。"""
        if not student_answer or not student_answer.strip():
            return 0.0, "学生未作答或答案为空"

        if not question.standard_answer or not question.standard_answer.strip():
            logger.warning(f"题目 {question.id} 没有标准答案，无法进行正则匹配评分")
            return 0.0, "题目缺少标准答案，无法评分"

        cleaned_answer = clean_recognition_text_for_matching(student_answer, question.id)
        is_match = simple_answer_match(
            student_answer=student_answer,
            standard_answer=question.standard_answer,
            question_id=question.id,
        )

        if is_match:
            score = question.score
            rationale = f"答案正确。学生答案{cleaned_answer}与标准答案相符。"
        else:
            score = 0.0
            rationale = f"答案错误。学生答案{cleaned_answer}与标准答案不相符。"
        logger.info(f"分数{score}，理由{rationale}")
        # 显式删除张量引用，释放GPU显存
        try:
            del inputs, output_ids, generated_ids
        except:
            pass
        
        # 强制清理CUDA缓存和垃圾回收
        torch.cuda.empty_cache()
        gc.collect()
        
        return score, rationale

    def _parse_score_and_rationale(self, output_text: str, max_score: float) -> Tuple[float, str]:
        """
        宽松解析模型输出，尽可能提取 score 与 rationale。
        优先解析 JSON；若失败，使用正则与启发式。
        """
        try:
            text = (output_text or "").replace("<|im_end|>", "").strip()

            # 1) 优先尝试 JSON（静默解析，不触发外部JSON日志）
            data: Dict[str, Any] = {}
            try:
                # 优先解析 ```json ... ``` 代码块
                blocks = re.findall(r"```json\s*(.*?)\s*```", text, re.DOTALL)
                for b in blocks:
                    b = b.strip()
                    try:
                        data = json.loads(b)
                        break
                    except Exception:
                        continue
                # 若未解析到，尝试截取第一个花括号包裹的JSON对象
                if not data:
                    start = text.find('{')
                    end = text.rfind('}')
                    if start != -1 and end != -1 and end > start:
                        candidate = text[start:end+1]
                        try:
                            data = json.loads(candidate)
                        except Exception:
                            pass
                # 若仍未解析到，尝试整体解析
                if not data:
                    try:
                        data = json.loads(text)
                    except Exception:
                        data = {}
            except Exception:
                data = {}

            # 如果JSON解析失败，尝试从不完整的JSON中提取score和rationale
            if not data:
                data = {}
                try:
                    # 只匹配整数分数，不匹配小数
                    score_match = re.search(r'"score"\s*:\s*([0-9]+)', text)
                    if score_match:
                        data["score"] = float(score_match.group(1))
                    
                    rationale_match = re.search(r'"rationale"\s*:\s*"([^"]*)', text)
                    if rationale_match:
                        data["rationale"] = rationale_match.group(1)
                except Exception:
                    pass

            def _to_float(val: Any) -> Optional[float]:
                if val is None:
                    return None
                if isinstance(val, (int, float)):
                    return float(val)
                s = str(val)
                m = re.search(r"([0-9]+(?:\.[0-9]+)?)", s)
                return float(m.group(1)) if m else None

            def _clamp(v: Optional[float]) -> float:
                if v is None:
                    return 0.0
                return max(0.0, min(float(v), float(max_score)))

            score_val = None
            rationale_val = None

            if isinstance(data, dict) and data:
                # 支持多种键名
                lower = {str(k).lower(): v for k, v in data.items()}
                score_val = _to_float(
                    lower.get("score")
                    or data.get("得分")
                    or data.get("分数")
                )
                rationale_val = (
                    lower.get("rationale")
                    or data.get("comment")
                    or data.get("explanation")
                    or data.get("理由")
                    or data.get("原因")
                    or data.get("说明")
                )

            # 2) 若JSON未取到分数，使用正则提取（严格避免误提取题目总分，只匹配整数）
            if score_val is None:
                patterns = [
                    # 优先匹配明确的最终评分关键词（只匹配整数）
                    r"(?:最终评分|最终得分|最终分数)(?:为|是)?\s*([0-9]+)\s*分?",
                    r"(?:故|因此|所以)(?:最终评分|最终得分|评分)(?:为|是)?\s*([0-9]+)\s*分?",
                    r"(?:得分|分数)\s*[：:]\s*([0-9]+)",
                    r"(?i)\bscore\s*[:=]\s*([0-9]+)",
                    # 移除包含"总分"的模式，避免误提取题目总分（只匹配整数）
                    r"(?:得分|评分)\s*([0-9]+)\s*分",
                ]
                for p in patterns:
                    m = re.search(p, text)
                    if m:
                        score_val = _to_float(m.group(1))
                        break

            # 3) 若仍未取到，兜底取文本中有明确分数上下文的整数
            if score_val is None:
                # 只在有明确分数上下文时提取数字，避免误提取满分等无关数字
                contextual_patterns = [
                    r"(?:得分|评分|分数|给分|扣分|获得)\s*([0-9]+)\s*分",
                    r"(?:最终|总共|共计|总计)(?:得分|评分|分数)\s*([0-9]+)\s*分?",
                    r"(?:应得|应给|给予)\s*([0-9]+)\s*分",
                    r"(?:评为|定为|判为)\s*([0-9]+)\s*分",
                ]
                for p in contextual_patterns:
                    m = re.search(p, text)
                    if m:
                        score_val = _to_float(m.group(1))
                        break
                
                # 如果仍未找到有上下文的分数，返回0分
                if score_val is None:
                    score_val = 0.0

            # 4) 提取 rationale（若未取到，用整体文本作为理由）
            if rationale_val is None:
                r_patterns = [
                    r"(?i)\brationale\s*[:=]\s*(.+)",
                    r"(?:评分理由|理由|原因|说明|依据)\s*[：:]\s*(.+)",
                ]
                for p in r_patterns:
                    m = re.search(p, text)
                    if m:
                        rationale_val = m.group(1).strip()
                        break
                if rationale_val is None:
                    rationale_val = text.strip() or "未提供评分理由。"

            return _clamp(score_val), str(rationale_val)
        except Exception:
            # 兜底：不记录解析错误日志，只返回合理的默认值
            if not text:
                return 0.0, "未提供评分理由。"
            # 最后的兜底：只在有明确分数上下文时提取整数，避免误提取满分
            contextual_patterns = [
                r"(?:得分|评分|分数|给分|扣分|获得)\s*([0-9]+)\s*分",
                r"(?:最终|总共|共计|总计)(?:得分|评分|分数)\s*([0-9]+)\s*分?",
                r"(?:应得|应给|给予)\s*([0-9]+)\s*分",
                r"(?:评为|定为|判为)\s*([0-9]+)\s*分",
            ]
            score = 0.0
            for p in contextual_patterns:
                m = re.search(p, text)
                if m:
                    score = float(m.group(1))
                    break
            score = max(0.0, min(score, float(max_score)))
            return score, (text.strip() or "未提供评分理由。")
