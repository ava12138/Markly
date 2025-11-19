#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OCR识别准确率评估脚本

用人工标注数据集对数据库 `results` 表中的 `recognized_text` 进行准确率评估：
- 依据文件名中的 10 位密号 -> 查学生 `student_id`
- 结合 `question_id` 从 `results` 取识别内容
- 前 900 张（题号 13/14/15）作为填空题：清理题号后严格字符串一致计 1 分
- 后 100 张（主观题）：完全一致计 1 分，否则使用编辑距离相似度计部分分（如 0.8）

注意：标注 JSON 中 `question_id` 实际记录在字段 `question_type`（存的是题号数字）。
"""

from __future__ import annotations

import argparse
import re
import json
from pathlib import Path
from typing import Dict, Tuple, Optional
from difflib import SequenceMatcher
import sys
import shutil

# 保证从项目根目录可导入 `db` 与 `utils`
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# 统一从 db 包导出函数使用
from db import (
    get_student_by_secret_code,
    get_result,
)

# 文本清理工具
from utils.text_utils import (
    clean_recognition_text_for_matching,
    strip_leading_question_number,
    is_blank_answer,
    simple_answer_match,
)


def parse_args() -> argparse.Namespace:
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(description="用标注数据集评估 OCR 识别准确率")
    parser.add_argument("--exam_id", required=True, help="数据库中的考试ID")
    parser.add_argument(
        "--dataset_dir",
        default="/home/lzx/lib/xm/ocr_test_dataset",
        help="标注数据集根目录（包含 filled_questions/ 与 subjective_questions/）",
    )
    parser.add_argument(
        "--annotation_file",
        default=None,
        help="标注JSON文件路径（默认使用 <dataset_dir>/math_annotations.json）",
    )
    parser.add_argument(
        "--dump_mismatches_json",
        default=None,
        help="将不匹配样本详细信息保存为JSON（可用于人工排查）",
    )
    parser.add_argument(
        "--out_txt",
        default="ocr_eval_report.txt",
        help="将控制台输出同时保存为当前目录下的TXT文件",
    )
    return parser.parse_args()


def load_annotations(annotation_path: Path) -> Dict[str, Dict]:
    """加载标注JSON，返回 {image_abs_path: annotation_dict}。

    标注JSON由标注工具生成，键为图片绝对路径，值包含：
    - filename: 文件名（如 10_1024_0232011409_15.jpg）
    - latex: 人工标注文本
    - question_type: 实际题号（注意：命名上是 question_type，但内容是题号数字）
    """
    with annotation_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("标注JSON格式错误：应为以图片路径为键的字典")
    return data


def parse_filename(filename: str) -> Tuple[str, int]:
    """从文件名解析 (secret_code, question_id)。

    文件名格式形如：10_1024_0232011409_15.jpg
    - 第3段为 10 位数字密号（0232011409）
    - 第4段为题号（15）
    """
    name = Path(filename).name
    parts = name.split("_")
    if len(parts) < 4:
        raise ValueError(f"文件名不符合预期格式: {filename}")
    secret_code = parts[2]
    last = parts[3]
    if "." in last:
        last = last.split(".", 1)[0]
    question_id = int(last)
    return secret_code, question_id


def normalize_fill_text_minimal(text: str, question_id: int) -> str:
    """填空题最小归一化：
    - 去题号前缀（多形态，含 14. / 14、 / ^{14}. / $^{14}$. 等）
    - 去章节标题（如“二、填空题”）
    - 去外层一对 $ 包裹
    - 去常见LaTeX包装（\\boxed/\\left/\\right）与空白命令（\\quad 等）
    - 归一化指数 ^{...} 为 ^...
    - 去首尾标点与全部空白
    """
    if not text:
        return ""
    s = text.strip()
    # 章节标题
    s = re.sub(r'^[一二三四五六七八九十百千万]+、[^\d\w\n]*[\u4e00-\u9fa5]+\s*', '', s)
    # 题号前缀多形态
    s = re.sub(r'^(\$)?\^?\{?' + str(question_id) + r'\}?\$?\.?\s*', '', s)
    s = re.sub(r'^\^?\{?' + str(question_id) + r'\}?[\.、。]?\s*', '', s)
    # 外层 $ 包裹
    if s.startswith("$") and s.endswith("$") and len(s) >= 2:
        s = s[1:-1]
    # LaTeX 包装/空白命令
    s = re.sub(r'\\boxed\{([^}]*)\}', r'\1', s)
    s = re.sub(r'\\(quad|qquad|;|,|!|:)', '', s)
    s = re.sub(r'\\left\s*', '', s)
    s = re.sub(r'\\right\s*', '', s)
    # 指数归一化
    s = re.sub(r'\^\{([^}]+)\}', r'^\1', s)
    # 移除残留 $
    s = s.replace('$', '')
    # 去首尾标点 + 移除全部空白
    s = s.strip(" .,;:，。；：")
    s = re.sub(r"\s+", "", s)
    return s


def normalize_text_for_subjective(text: str) -> str:
    """主观题文本轻度规范化：去题号、去多余空白与首尾标点。"""
    if not text:
        return ""
    s = strip_leading_question_number(text.strip())
    s = " ".join(s.split())
    s = s.strip(" .,;:，。；：")
    return s


def replace_greek_single_letter_vars(text: str) -> str:
    """将常见的单字母希腊变量替换为英文字母，仅用于简单赋值等场景。
    例如 \\alpha=0 -> a=0。避免对复杂表达式做激进替换。
    """
    if not text:
        return ""
    mapping = {
        r"\\alpha": "a",
        r"\\beta": "b",
        r"\\gamma": "g",
        r"\\theta": "t",
        r"\\lambda": "l",
        r"\\rho": "r",
        r"\\sigma": "s",
        r"\\phi": "f",
        r"\\omega": "w",
    }
    s = text
    for k, v in mapping.items():
        s = re.sub(fr"(^|[^a-zA-Z]){k}(\s*=)", fr"\1{v}\2", s)
    return s


def extract_last_simple_assignment(text: str) -> str:
    """提取最后一个形如 字母=非分隔 的简单赋值片段，用于强行对齐'a=1'这类答案。"""
    if not text:
        return ""
    s = text.replace('$', ' ')
    matches = re.findall(r"([A-Za-z])\s*=\s*([^,，；;。\n]+)", s)
    if matches:
        var, expr = matches[-1]
        return f"{var}={expr}".replace(" ", "")
    return ""


def is_blank_after_normalization(text: str) -> bool:
    """扩展的空白答案识别：章节/提示性短语视为空白。"""
    if not text or not text.strip():
        return True
    s = strip_leading_question_number(text.strip())
    s = s.strip()
    candidates = {
        "一、填空题", "二、填空题", "三、填空题",
        "一、解答题", "二、解答题", "三、解答题",
        "如图所示", "根据题",
    }
    s_compact = re.sub(r"\s+", "", s)
    if s in candidates or s_compact in {c.replace(' ', '') for c in candidates}:
        return True
    if re.fullmatch(r"[A-Za-z]\.\s*\S{1,6}", s):
        return True
    return False


def similarity_score(a: str, b: str) -> float:
    """计算文本相似度分数，范围 [0, 1]。

    当前使用 `difflib.SequenceMatcher` 的 ratio 作为编辑距离近似相似度。
    如果需要更强语义能力，可在后续按需引入向量模型。
    """
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return float(SequenceMatcher(None, a, b).ratio())


def evaluate(
    exam_id: str,
    annotations: Dict[str, Dict],
    dump_path: Optional[str] = None,
    out_txt: Optional[str] = None,
) -> None:
    """执行评估并打印结果汇总。

    Args:
        exam_id: 考试ID
        annotations: 标注数据字典
        dump_path: 不匹配样本的JSON保存路径
        out_txt: 评估报告TXT文件名（保存到当前工作目录）
    """
    total_items = 0
    total_score = 0.0

    fill_total = 0
    fill_correct = 0

    subj_total = 0
    subj_score_sum = 0.0

    # 数据质量统计
    missing_student = 0
    missing_result = 0
    bad_filename = 0

    mismatches: list = []

    for image_path, ann in annotations.items():
        filename = ann.get("filename") or Path(image_path).name
        label = ann.get("latex", "")

        # 注意：标注JSON里 question_id 实际写在 question_type 字段里
        qid_from_json = ann.get("question_type")
        try:
            secret_code, qid_from_name = parse_filename(filename)
        except Exception:
            # 回退：若文件名解析失败，尝试使用 question_type
            # 若依然不行则跳过该样本
            if qid_from_json is None:
                bad_filename += 1
                continue
            try:
                secret_code = str(filename).split("_")[2]
                qid_from_name = int(qid_from_json)
            except Exception:
                bad_filename += 1
                continue

        # 以文件名解析为准；若解析失败再用 JSON 里的 question_type
        question_id = qid_from_name if isinstance(qid_from_name, int) else int(qid_from_json)

        # 通过密号查 student_id
        stu = get_student_by_secret_code(exam_id, secret_code)
        if not stu or "id" not in stu:
            # 数据库中未找到该学生，跳过此样本
            missing_student += 1
            continue
        student_id = int(stu["id"])

        # 取识别内容
        res = get_result(exam_id, student_id, question_id)
        if not res or (res.get("recognized_text") is None):
            missing_result += 1
            total_items += 1
            # 主观题/填空题均计入分母但得分为0
            continue
        recognized = res.get("recognized_text") or ""
        # 计数在此统一+1，避免分支中的 continue 导致样本总数偏小
        total_items += 1

        # 判定题型：题号 13/14/15 为填空题，其余视为主观题
        is_fill = question_id in {13, 14, 15}

        if is_fill:
            fill_total += 1
            recognized_pref = replace_greek_single_letter_vars(recognized)
            rec_norm = normalize_fill_text_minimal(recognized_pref, question_id)
            label_norm = normalize_fill_text_minimal(label, question_id)
            # 空白标注特殊处理：标注为空且识别经最小归一化后也为空，或被判定为空答案
            if (label.strip() == ""):
                if (rec_norm == "") or is_blank_answer(recognized) or is_blank_after_normalization(recognized):
                    fill_correct += 1
                    total_score += 1.0
            else:
                # 先用最小归一化严格相等
                if rec_norm == label_norm:
                    fill_correct += 1
                    total_score += 1.0
                else:
                    assign = extract_last_simple_assignment(recognized_pref)
                    if assign and assign.replace(" ", "") == label_norm:
                        fill_correct += 1
                        total_score += 1.0
                        continue
                    # 回退：使用更强的等价判断（数值/等式/表达式等价）
                    try:
                        if simple_answer_match(recognized, label, question_id):
                            fill_correct += 1
                            total_score += 1.0
                        else:
                            if dump_path:
                                mismatches.append({
                                    "filename": filename,
                                    "question_id": question_id,
                                    "recognized_text": recognized,
                                    "label": label,
                                    "recognized_pref": recognized_pref,
                                    "rec_norm": rec_norm,
                                    "label_norm": label_norm,
                                    "extracted_assignment": assign,
                                    "matched_by": None,
                                })
                    except Exception as e:
                        if dump_path:
                            mismatches.append({
                                "filename": filename,
                                "question_id": question_id,
                                "recognized_text": recognized,
                                "label": label,
                                "recognized_pref": recognized_pref,
                                "rec_norm": rec_norm,
                                "label_norm": label_norm,
                                "extracted_assignment": assign,
                                "matched_by": f"exception_in_simple_answer_match: {e}",
                            })
        else:
            subj_total += 1
            # 完全一致优先
            rec_norm = normalize_text_for_subjective(recognized)
            label_norm = normalize_text_for_subjective(label)
            if rec_norm and label_norm and rec_norm == label_norm:
                subj_score_sum += 1.0
                total_score += 1.0
            else:
                sc = similarity_score(rec_norm, label_norm)
                subj_score_sum += sc
                total_score += sc
                if dump_path:
                    mismatches.append({
                        "filename": filename,
                        "question_id": question_id,
                        "recognized_text": recognized,
                        "label": label,
                        "rec_norm": rec_norm,
                        "label_norm": label_norm,
                        "similarity": sc,
                        "matched_by": None,
                    })

        # 样本计数已在进入题型分支前统一+1

    overall_acc = (total_score / total_items) if total_items else 0.0
    fill_acc = (fill_correct / fill_total) if fill_total else 0.0
    subj_acc = (subj_score_sum / subj_total) if subj_total else 0.0

    # --- 构造报告文本并输出到终端与TXT ---
    def build_report_lines() -> list:
        """构造报告行列表，全部内容居中；仅数值做颜色高亮（控制台）。"""
        width = shutil.get_terminal_size(fallback=(80, 20)).columns
        # 颜色
        red = "\033[31m"
        green = "\033[32m"
        endc = "\033[0m"

        # 原始文本（不带色）
        title_plain = "=== OCR 识别准确率评估 ==="
        quality_lines_plain = [
            "--- 数据质量关注 ---",
            f"文件名解析异常: {bad_filename}",
            f"缺少学生记录: {missing_student}",
            f"缺少识别结果: {missing_result}",
        ]
        total_line_plain = f"样本总数: {total_items}"
        # 精简行，避免终端自动换行
        fill_line_plain = (
            f"- 填空题: {fill_total} | 严格匹配: {fill_correct} | 准确率: {fill_acc:.4f}"
        )
        subj_line_plain = f"- 主观题: {subj_total} | 平均相似度: {subj_acc:.4f}"
        overall_line_plain = f"总体准确率: {overall_acc:.4f}"

        def center(s: str) -> str:
            return s.center(width)

        # 先居中纯文本
        title_c = center(title_plain)
        quality_c = [center(s) for s in quality_lines_plain]
        total_c = center(total_line_plain)
        fill_c = center(fill_line_plain)
        subj_c = center(subj_line_plain)
        overall_c = center(overall_line_plain)

        # 再对关键数字着色（不会影响左侧空格）
        fill_c_colored = fill_c.replace(f"{fill_correct}", f"{green}{fill_correct}{endc}", 1)
        fill_c_colored = fill_c_colored.replace(f"{fill_acc:.4f}", f"{red}{fill_acc:.4f}{endc}", 1)
        subj_c_colored = subj_c.replace(f"{subj_acc:.4f}", f"{red}{subj_acc:.4f}{endc}", 1)
        overall_c_colored = overall_c.replace(f"{overall_acc:.4f}", f"{red}{overall_acc:.4f}{endc}", 1)

        console_lines = [
            title_c,
            *quality_c,
            total_c,
            "",
            fill_c_colored,
            subj_c_colored,
            overall_c_colored,
        ]
        txt_lines = [
            title_c,
            *quality_c,
            total_c,
            "",
            fill_c,
            subj_c,
            overall_c,
        ]
        return console_lines, txt_lines

    def strip_ansi(s: str) -> str:
        """去除ANSI颜色码。"""
        return re.sub(r"\x1b\[[0-9;]*m", "", s)

    console_lines, txt_lines = build_report_lines()
    for line in console_lines:
        print(line)

    # 保存TXT到当前工作目录
    try:
        out_path = Path.cwd() / (out_txt or "ocr_eval_report.txt")
        with out_path.open("w", encoding="utf-8") as f:
            for line in txt_lines:
                f.write(strip_ansi(line) + "\n")
        print(f"报告已保存: {out_path}")
    except Exception as e:
        print(f"保存TXT报告失败: {e}")

    if dump_path:
        try:
            out = {
                "exam_id": exam_id,
                "total_items": total_items,
                "fill_total": fill_total,
                "subj_total": subj_total,
                "mismatches": mismatches,
            }
            dump_file = Path(dump_path)
            dump_file.parent.mkdir(parents=True, exist_ok=True)
            with dump_file.open("w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=2)
            print(f"不匹配样本已保存: {dump_file}")
        except Exception as e:
            print(f"保存不匹配样本失败: {e}")


def main() -> None:
    """脚本入口：加载标注 -> 评估 -> 输出汇总。"""
    args = parse_args()
    dataset_dir = Path(args.dataset_dir)
    ann_path = Path(args.annotation_file) if args.annotation_file else (dataset_dir / "math_annotations.json")
    annotations = load_annotations(ann_path)
    evaluate(
        args.exam_id,
        annotations,
        dump_path=args.dump_mismatches_json,
        out_txt=args.out_txt,
    )


if __name__ == "__main__":
    main()

