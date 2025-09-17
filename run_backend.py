import sys
import signal
import logging
from pathlib import Path

# 配置后端统一日志格式
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# 将项目根目录加入 sys.path，确保 "utils" 等顶层包在任何启动路径都可导入
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

import uvicorn
import os
from utils.gpu_utils import get_free_gpu
from core.ocr.providers.local_service.service import OCRService
from core.graders.api_grader import GRADING_INTERRUPTED
from dotenv import load_dotenv
load_dotenv(override=True)
"""运行 GPU FastAPI 后端脚本
使用:  python -m scripts.run_backend  或 python scripts/run_backend.py
"""

# 全局变量保存OCR服务实例
ocr_service = None

def signal_handler(signum, frame):
    """信号处理函数 - 优雅关闭服务"""
    print(f"\n📢 收到信号 {signum}，正在关闭服务...")
    
    # 停止OCR服务
    if ocr_service:
        try:
            ocr_service.stop_service()
            print("✅ OCR服务已停止")
        except Exception as e:
            print(f"⚠️ 停止OCR服务时发生错误: {e}")
    
    # 设置阅卷中断标志
    GRADING_INTERRUPTED.set()
    print("🔄 正在退出...")
    sys.exit(0)

# 预热 OCR Worker 并动态选择 GPU
gpu_id = get_free_gpu()
if gpu_id is not None:
    print(f"✅ 将使用 GPU {gpu_id}。")
    os.environ['CUDA_VISIBLE_DEVICES'] = str(gpu_id)
else:
    print("ℹ️  将由系统自动分配GPU。")

# 实例化一次以启动后台进程
ocr_service = OCRService()

# 注册信号处理器
signal.signal(signal.SIGINT, signal_handler)  # Ctrl+C
signal.signal(signal.SIGTERM, signal_handler)  # 终止信号

if __name__ == "__main__":
    try:
        print("🚀 正在启动后端服务...")
        print("💡 使用 Ctrl+C 可以优雅关闭服务")
        
        uvicorn.run(
            "backend.main:app",
            host="0.0.0.0",
            port=int(os.environ.get("BACKEND_PORT", 8088)),
            reload=False,
            workers=int(os.environ.get("BACKEND_WORKERS", 1)),
        )
    except KeyboardInterrupt:
        print("\n📢 用户请求中断，正在关闭服务...")
        signal_handler(signal.SIGINT, None)
    except Exception as e:
        print(f"❌ 启动后端服务失败: {e}")
        if ocr_service:
            try:
                ocr_service.stop_service()
            except:
                pass
        sys.exit(1) 