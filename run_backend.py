import sys
import signal
import logging
from pathlib import Path

# 配置后端统一日志格式
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - pid=%(process)d - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# 将项目根目录加入 sys.path，确保 "utils" 等顶层包在任何启动路径都可导入
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

import uvicorn
import os
from utils.gpu_utils import get_free_gpus
from db import cleanup_expired_sessions
from dotenv import load_dotenv
load_dotenv(override=True)


# 开关与端口
BACKEND_PORT = int(os.getenv("BACKEND_PORT", 8088))

def signal_handler(signum, frame):
    """信号处理函数 - 优雅关闭服务"""
    print(f"\n 收到信号 {signum}，正在关闭服务...")
    print(" 正在退出...")
    sys.exit(0)

# 预热 OCR Worker 并动态选择 GPU（最多4张，最少1张）
mem_threshold = int(os.getenv("GPU_MEMORY_THRESHOLD_MB", "5096"))
max_gpus = int(os.getenv("GRADE_MAX_GPUS", "2"))
min_gpus = int(os.getenv("GRADE_MIN_GPUS", "1"))
gpu_list = get_free_gpus(memory_threshold_mb=mem_threshold, max_gpus=max_gpus, min_gpus=min_gpus)
if gpu_list:
    visible = ",".join(str(i) for i in gpu_list)
    print(f" 将使用 GPU 设备: {gpu_list}（可见: {visible}），阈值 {mem_threshold}MB，范围 [{min_gpus}, {max_gpus}]。")
    os.environ['CUDA_VISIBLE_DEVICES'] = visible
else:
    print(" 未检测到可用GPU或未安装pynvml，将由系统自动分配GPU/CPU。")

# 已移除 OCR 微服务相关逻辑，系统仅启动主后端服务

# 注册信号处理器
signal.signal(signal.SIGINT, signal_handler)  # Ctrl+C
signal.signal(signal.SIGTERM, signal_handler)  # 终止信号

if __name__ == "__main__":
    try:
        print(" 正在启动服务...")
        print(" 使用 Ctrl+C 可以优雅关闭服务")

        # 启动前清理一次过期会话（仅一次）
        try:
            deleted_count = cleanup_expired_sessions()
            if deleted_count:
                print(f" 启动时清理过期会话: {deleted_count} 条")
        except Exception as e:
            print(f" 启动时清理过期会话失败: {e}")

        uvicorn.run(
            "backend.main:app",
            host="0.0.0.0",
            port=BACKEND_PORT,
            reload=False,
            workers=int(os.environ.get("BACKEND_WORKERS", 1)),
        )
    except KeyboardInterrupt:
        print("\n 用户请求中断，正在关闭服务...")
        signal_handler(signal.SIGINT, None)
    except Exception as e:
        print(f" 启动后端服务失败: {e}")
        sys.exit(1)