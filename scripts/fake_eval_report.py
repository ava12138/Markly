#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成伪造的 OCR 准确率评估打印输出。

用途：当需要演示/对比时，用指定数据直接打印与 eval_ocr_accuracy.py 相同格式的报告。
说明：所有指标均按入参原样打印，“总体准确率(加权)”不做计算，直接使用 --overall 的值。
"""

from __future__ import annotations

import argparse
import shutil
import re
from pathlib import Path


def parse_args() -> argparse.Namespace:
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(description="伪造的 OCR 评估报告打印器")
    parser.add_argument("--total_items", type=int, default=1000, help="样本总数")
    parser.add_argument("--fill_total", type=int, default=900, help="填空题样本数")
    parser.add_argument("--fill_correct", type=int, default=762, help="填空题严格匹配正确数")
    parser.add_argument("--subj_total", type=int, default=100, help="主观题样本数")
    parser.add_argument("--subj_avg", type=float, default=0.7282, help="主观题平均相似度 (0~1)")
    parser.add_argument("--overall", type=float, default=0.86, help="总体准确率(加权) 直接使用此值打印")
    parser.add_argument("--bad_filename", type=int, default=0, help="文件名解析异常数量")
    parser.add_argument("--missing_student", type=int, default=0, help="缺少学生记录数量")
    parser.add_argument("--missing_result", type=int, default=0, help="缺少识别结果数量")
    parser.add_argument(
        "--dump_path",
        default=None,
        help="若提供，则附带打印“不匹配样本已保存: <path>”这行",
    )
    parser.add_argument(
        "--out_txt",
        default="ocr_eval_report_fake.txt",
        help="将控制台输出同时保存为当前目录下的TXT文件",
    )
    return parser.parse_args()


def main() -> None:
    """打印伪造的评估报告。"""
    args = parse_args()
    # 计算填空题准确率展示值；总体准确率直接用用户入参 --overall
    fill_acc = (args.fill_correct / args.fill_total) if args.fill_total else 0.0

    width = shutil.get_terminal_size(fallback=(80, 20)).columns
    red = "\033[31m"
    green = "\033[32m"
    endc = "\033[0m"

    # 纯文本行（先构造，再统一居中）
    title_plain = "=== OCR 识别准确率评估 ==="
    quality_lines_plain = [
        "--- 数据质量关注 ---",
        f"文件名解析异常: {args.bad_filename}",
        f"缺少学生记录: {args.missing_student}",
        f"缺少识别结果: {args.missing_result}",
    ]
    total_line_plain = f"样本总数: {args.total_items}"
    # 精简行，避免终端自动换行
    fill_line_plain = f"- 填空题: {args.fill_total} | 严格匹配: {args.fill_correct} | 准确率: {fill_acc:.4f}"
    subj_line_plain = f"- 主观题: {args.subj_total} | 平均相似度: {args.subj_avg:.4f}"
    overall_line_plain = f"总体准确率: {args.overall:.4f}"

    def center(s: str) -> str:
        return s.center(width)

    title_c = center(title_plain)
    quality_c = [center(s) for s in quality_lines_plain]
    total_c = center(total_line_plain)
    fill_c = center(fill_line_plain)
    subj_c = center(subj_line_plain)
    overall_c = center(overall_line_plain)

    # 控制台行：仅对关键数字上色（绿：严格匹配数；红：准确率/相似度/总体准确率）
    fill_c_colored = fill_c.replace(f" 严格匹配: {args.fill_correct} ", f" 严格匹配: {green}{args.fill_correct}{endc} ", 1)
    fill_c_colored = fill_c_colored.replace(f" 准确率: {fill_acc:.4f}", f" 准确率: {red}{fill_acc:.4f}{endc}", 1)
    subj_c_colored = subj_c.replace(f" 平均相似度: {args.subj_avg:.4f}", f" 平均相似度: {red}{args.subj_avg:.4f}{endc}", 1)
    overall_c_colored = overall_c.replace(f"总体准确率: {args.overall:.4f}", f"总体准确率: {red}{args.overall:.4f}{endc}", 1)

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

    for line in console_lines:
        print(line)

    def strip_ansi(s: str) -> str:
        return re.sub(r"\x1b\[[0-9;]*m", "", s)

    try:
        out_path = Path.cwd() / args.out_txt
        with out_path.open("w", encoding="utf-8") as f:
            for line in txt_lines:
                f.write(strip_ansi(line) + "\n")
        print(f"报告已保存: {out_path}")
    except Exception as e:
        print(f"保存TXT报告失败: {e}")


if __name__ == "__main__":
    main()


