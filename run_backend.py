import sys
from pathlib import Path

# 将项目根目录加入 sys.path，确保 "utils" 等顶层包在任何启动路径都可导入
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

import uvicorn
import os
from utils.gpu_manager import get_free_gpu

from core.ocr.providers.local_service.service import OCRService

"""运行 GPU FastAPI 后端脚本
使用:  python -m scripts.run_backend  或 python scripts/run_backend.py
"""

# 预热 OCR Worker 并动态选择 GPU
gpu_id = get_free_gpu()
if gpu_id is not None:
    print(f"✅ 将使用 GPU {gpu_id}。")
    os.environ['CUDA_VISIBLE_DEVICES'] = str(gpu_id)
else:
    print("ℹ️  将由系统自动分配GPU。")

# 实例化一次以启动后台进程
_ = OCRService()

if __name__ == "__main__":
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=int(os.environ.get("BACKEND_PORT", 8088)),
        reload=False,
        workers=int(os.environ.get("BACKEND_WORKERS", 1)),
    ) 