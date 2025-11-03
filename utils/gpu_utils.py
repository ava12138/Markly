"""GPU 相关辅助函数"""
from __future__ import annotations

from typing import Optional, List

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


def get_free_gpus(
    memory_threshold_mb: int = 500,
    max_gpus: int = 4,
    min_gpus: int = 1,
) -> Optional[List[int]]:
    """选择一组空闲/较空闲的GPU索引。

    - 优先选择显存占用低于阈值的设备；若不足则补充占用最小的设备。
    - 限制最多使用 `max_gpus`、最少使用 `min_gpus`（若可用设备不足，则返回可用的数量）。

    返回：GPU索引列表；当无法检测GPU（未安装驱动/库）时返回 None。
    """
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
        if device_count == 0:
            nvmlShutdown()
            return []

        # 采集设备占用信息
        usage: List[tuple[int, int]] = []  # (idx, used_mb)
        for idx in range(device_count):
            handle = nvmlDeviceGetHandleByIndex(idx)
            mem = nvmlDeviceGetMemoryInfo(handle)
            used_mb = mem.used // (1024 ** 2)
            usage.append((idx, used_mb))

        # 低占用候选与总体排序
        low_usage = [idx for idx, used in usage if used < memory_threshold_mb]
        usage_sorted = sorted(usage, key=lambda x: x[1])

        # 目标数量范围
        use_max = max(1, max_gpus)
        use_min = max(1, min_gpus)
        use_max = min(use_max, device_count)
        use_min = min(use_min, use_max)

        selected: List[int] = []
        if low_usage:
            # 先填充低占用 GPU
            selected.extend(low_usage[:use_max])
        
        # 若不足最小需求，则继续按最小占用补齐
        if len(selected) < use_min:
            for idx, _ in usage_sorted:
                if idx not in selected:
                    selected.append(idx)
                    if len(selected) >= use_min:
                        break

        # 最终裁剪到最大值
        selected = selected[:use_max]

        nvmlShutdown()
        return selected
    except Exception:
        # 无 GPU 或未安装 pynvml
        return None