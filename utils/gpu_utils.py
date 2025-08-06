"""GPU 相关辅助函数"""
from __future__ import annotations

from typing import Optional

def get_free_gpu(memory_threshold_mb: int = 500) -> Optional[int]:
    """查找显存占用低于阈值的 GPU ID。

    当未安装 NVIDIA 驱动 / pynvml 时返回 None，由调用方自行决定。"""
    try:
        from pynvml import (
            nvmlInit,
            nvmlDeviceGetCount,
            nvmlDeviceGetHandleByIndex,
            nvmlDeviceGetMemoryInfo,
            nvmlShutdown,
        )

        nvmlInit()
        device_count = nvmlDeviceGetCount()
        candidates = []
        for idx in range(device_count):
            handle = nvmlDeviceGetHandleByIndex(idx)
            mem = nvmlDeviceGetMemoryInfo(handle)
            used_mb = mem.used // (1024 ** 2)
            if used_mb < memory_threshold_mb:
                candidates.append((idx, used_mb))

        # 若无低于阈值的 GPU，则选择使用量最小的
        if not candidates:
            best_gpu, _ = min(
                (
                    (i, nvmlDeviceGetMemoryInfo(nvmlDeviceGetHandleByIndex(i)).used)
                    for i in range(device_count)
                ),
                key=lambda x: x[1],
            )
            nvmlShutdown()
            return best_gpu

        best_gpu = min(candidates, key=lambda x: x[1])[0]
        nvmlShutdown()
        return best_gpu

    except Exception:
        # 无 GPU 或未安装 pynvml
        return None 