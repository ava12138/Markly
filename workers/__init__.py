"""
Workers Package
独立于FastAPI的Worker进程，负责从Redis队列消费任务并执行。

架构说明：
- 每个Worker是独立的Python进程
- Worker从Redis队列dequeue任务
- Worker调用vLLM API执行推理（或直接调用core层）

启动方式：
    # GPU Worker（当前需要GPU）
    python scripts/run_workers.py --worker ocr --gpu 0
    python scripts/run_workers.py --worker grade --gpu 1

    # vLLM Worker（需要vLLM服务器运行）
    python scripts/run_workers.py --worker vllm --vllm-url http://localhost:8001/v1

    # 混合模式
    python scripts/run_workers.py --worker both --gpu 0,1 --vllm-url http://localhost:8001/v1
"""
from .ocr_worker import OCRWorker
from .grade_worker import GraderWorker
from .vllm_grader_worker import VLLMGraderWorker

__all__ = ["OCRWorker", "GraderWorker", "VLLMGraderWorker"]