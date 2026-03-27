#!/usr/bin/env python3
"""
Worker启动脚本
支持多种Worker类型：OCR、Grader（GPU）、vLLM Grader

使用方法：
    # 启动OCR Worker（需要GPU）
    python scripts/run_workers.py --worker ocr --gpu 0

    # 启动Grader Worker（需要GPU）
    python scripts/run_workers.py --worker grade --gpu 0

    # 启动vLLM Grader Worker（不需要GPU，通过HTTP调用vLLM服务）
    python scripts/run_workers.py --worker vllm --vllm-url http://localhost:8001/v1

    # 混合模式：OCR Worker + vLLM Grader
    python scripts/run_workers.py --worker mixed --gpu 0 --vllm-url http://localhost:8001/v1

    # 在多GPU上启动多个Worker
    python scripts/run_workers.py --worker mixed --gpu 0,1,2,3,4,5,6,7 --vllm-url http://localhost:8001/v1

    # 查看帮助
    python scripts/run_workers.py --help
"""
import argparse
import logging
import multiprocessing as mp
import os
import signal
import sys
import time
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv(project_root / ".env")


def run_ocr_worker(gpu_id: int, worker_id: str = None):
    """启动单个OCR Worker"""
    from workers.ocr_worker import OCRWorker

    worker = OCRWorker(
        worker_id=worker_id,
        gpu_id=gpu_id,
    )
    worker.run()


def run_grade_worker(gpu_id: int, worker_id: str = None):
    """启动单个Grader Worker（GPU版本）"""
    from workers.grade_worker import GraderWorker

    worker = GraderWorker(
        worker_id=worker_id,
        gpu_id=gpu_id,
    )
    worker.run()


def run_vllm_grader_worker(worker_id: str = None, vllm_url: str = None):
    """启动单个vLLM Grader Worker"""
    from workers.vllm_grader_worker import VLLMGraderWorker

    worker = VLLMGraderWorker(
        worker_id=worker_id,
        vllm_api_url=vllm_url,
    )
    worker.run()


def main():
    parser = argparse.ArgumentParser(
        description="Worker启动器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例：
  # 在GPU 0上启动OCR Worker
  python scripts/run_workers.py --worker ocr --gpu 0

  # 在GPU 0-3上启动Grader Worker（GPU版本）
  python scripts/run_workers.py --worker grade --gpu 0,1,2,3

  # 启动vLLM Grader Worker（无GPU，通过HTTP调用vLLM）
  python scripts/run_workers.py --worker vllm --vllm-url http://localhost:8001/v1

  # 混合模式：OCR Worker（GPU 0）+ vLLM Grader（无GPU）
  python scripts/run_workers.py --worker mixed --gpu 0 --vllm-url http://localhost:8001/v1

  # 8卡混合部署：4个OCR + 4个vLLM Grader
  python scripts/run_workers.py --worker mixed --gpu 0,1,2,3,4,5,6,7 \\
    --vllm-url http://localhost:8001/v1 --ocr-cnt 4 --vllm-grade-cnt 4
"""
    )
    parser.add_argument(
        "--worker",
        type=str,
        choices=["ocr", "grade", "vllm", "mixed", "both"],
        default="mixed",
        help="""
Worker类型:
  - ocr: 仅OCR Worker（需要GPU）
  - grade: 仅Grader Worker GPU版本（需要GPU）
  - vllm: 仅vLLM Grader Worker（不需要GPU，通过HTTP调用vLLM服务）
  - mixed: OCR + vLLM Grader（推荐）
  - both: OCR + Grader GPU版本（不推荐，已被mixed取代）
        """,
    )
    parser.add_argument(
        "--gpu",
        type=str,
        default="0",
        help="GPU ID，多个用逗号分隔，如 0,1,2,3",
    )
    parser.add_argument(
        "--vllm-url",
        type=str,
        default="http://localhost:8001/v1",
        help="vLLM API服务器地址",
    )
    parser.add_argument(
        "--ocr-cnt",
        type=int,
        default=1,
        help="OCR Worker数量",
    )
    parser.add_argument(
        "--grade-cnt",
        type=int,
        default=1,
        help="Grader Worker数量（GPU版本）",
    )
    parser.add_argument(
        "--vllm-grade-cnt",
        type=int,
        default=1,
        help="vLLM Grader Worker数量",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="日志级别",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    gpu_ids = [int(g.strip()) for g in args.gpu.split(",") if g.strip()]

    if not gpu_ids and args.worker in ["ocr", "grade", "mixed", "both"]:
        print("错误: OCR/Grader Worker必须指定至少一个GPU")
        sys.exit(1)

    vllm_url = args.vllm_url

    print(f"Worker类型: {args.worker}")
    if gpu_ids:
        print(f"GPU列表: {gpu_ids}")
    print(f"vLLM URL: {vllm_url}")
    print()

    processes = []
    process_info = []

    def signal_handler(signum, frame):
        print(f"\n收到信号 {signum}，正在优雅关闭所有Worker...")
        for p in processes:
            try:
                p.terminate()
            except Exception as e:
                print(f"终止进程 {p.pid} 失败: {e}")

        print("等待Worker进程结束...")
        for p in processes:
            p.join(timeout=10)
            if p.is_alive():
                print(f"强制杀死进程 {p.pid}")
                p.kill()

        print("所有Worker已关闭")
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        if args.worker == "ocr":
            ocr_cnt = args.ocr_cnt if args.ocr_cnt else len(gpu_ids)
            for i in range(min(ocr_cnt, len(gpu_ids))):
                gpu_id = gpu_ids[i % len(gpu_ids)]
                p = mp.Process(
                    target=run_ocr_worker,
                    args=(gpu_id, f"ocr_worker_gpu{gpu_id}_{i}"),
                    name=f"OCR-Worker-{i}-GPU{gpu_id}",
                )
                p.start()
                processes.append(p)
                process_info.append(f"OCR Worker {i} on GPU {gpu_id} (PID={p.pid})")
                print(f"启动: OCR Worker {i} on GPU {gpu_id} (PID={p.pid})")
                time.sleep(0.3)

        elif args.worker == "grade":
            grade_cnt = args.grade_cnt if args.grade_cnt else len(gpu_ids)
            for i in range(min(grade_cnt, len(gpu_ids))):
                gpu_id = gpu_ids[i % len(gpu_ids)]
                p = mp.Process(
                    target=run_grade_worker,
                    args=(gpu_id, f"grade_worker_gpu{gpu_id}_{i}"),
                    name=f"Grade-Worker-{i}-GPU{gpu_id}",
                )
                p.start()
                processes.append(p)
                process_info.append(f"Grade Worker {i} on GPU {gpu_id} (PID={p.pid})")
                print(f"启动: Grader Worker {i} on GPU {gpu_id} (PID={p.pid})")
                time.sleep(0.3)

        elif args.worker == "vllm":
            for i in range(args.vllm_grade_cnt):
                p = mp.Process(
                    target=run_vllm_grader_worker,
                    args=(f"vllm_grader_{i}", vllm_url),
                    name=f"VLLM-Grader-{i}",
                )
                p.start()
                processes.append(p)
                process_info.append(f"VLLM Grader Worker {i} (PID={p.pid})")
                print(f"启动: VLLM Grader Worker {i} (PID={p.pid})")
                time.sleep(0.3)

        elif args.worker == "mixed":
            ocr_cnt = min(args.ocr_cnt, len(gpu_ids))
            vllm_grade_cnt = args.vllm_grade_cnt

            for i in range(ocr_cnt):
                gpu_id = gpu_ids[i % len(gpu_ids)]
                p = mp.Process(
                    target=run_ocr_worker,
                    args=(gpu_id, f"ocr_worker_gpu{gpu_id}_{i}"),
                    name=f"OCR-Worker-{i}-GPU{gpu_id}",
                )
                p.start()
                processes.append(p)
                process_info.append(f"OCR Worker {i} on GPU {gpu_id} (PID={p.pid})")
                print(f"启动: OCR Worker {i} on GPU {gpu_id} (PID={p.pid})")
                time.sleep(0.3)

            for i in range(vllm_grade_cnt):
                p = mp.Process(
                    target=run_vllm_grader_worker,
                    args=(f"vllm_grader_{i}", vllm_url),
                    name=f"VLLM-Grader-{i}",
                )
                p.start()
                processes.append(p)
                process_info.append(f"VLLM Grader Worker {i} (PID={p.pid})")
                print(f"启动: VLLM Grader Worker {i} (PID={p.pid})")
                time.sleep(0.3)

        elif args.worker == "both":
            ocr_cnt = min(args.ocr_cnt, len(gpu_ids))
            grade_cnt = min(args.grade_cnt, len(gpu_ids))

            if ocr_cnt + grade_cnt > len(gpu_ids):
                print(f"警告: Worker数量 ({ocr_cnt + grade_cnt}) > GPU数量 ({len(gpu_ids)})，将复用GPU")

            for i in range(ocr_cnt):
                gpu_id = gpu_ids[i % len(gpu_ids)]
                p = mp.Process(
                    target=run_ocr_worker,
                    args=(gpu_id, f"ocr_worker_gpu{gpu_id}_{i}"),
                    name=f"OCR-Worker-{i}-GPU{gpu_id}",
                )
                p.start()
                processes.append(p)
                process_info.append(f"OCR Worker {i} on GPU {gpu_id} (PID={p.pid})")
                print(f"启动: OCR Worker {i} on GPU {gpu_id} (PID={p.pid})")
                time.sleep(0.3)

            for i in range(grade_cnt):
                gpu_id = gpu_ids[(ocr_cnt + i) % len(gpu_ids)]
                p = mp.Process(
                    target=run_grade_worker,
                    args=(gpu_id, f"grade_worker_gpu{gpu_id}_{i}"),
                    name=f"Grade-Worker-{i}-GPU{gpu_id}",
                )
                p.start()
                processes.append(p)
                process_info.append(f"Grade Worker {i} on GPU {gpu_id} (PID={p.pid})")
                print(f"启动: Grader Worker {i} on GPU {gpu_id} (PID={p.pid})")
                time.sleep(0.3)

        print(f"\n{'='*60}")
        print(f"共启动 {len(processes)} 个Worker:")
        for info in process_info:
            print(f"  - {info}")
        print(f"{'='*60}")
        print("按 Ctrl+C 停止所有Worker")
        print()

        for p in processes:
            p.join()

    except KeyboardInterrupt:
        print("\n收到键盘中断，正在关闭...")
        signal_handler(signal.SIGINT, None)


if __name__ == "__main__":
    main()