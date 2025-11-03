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
import subprocess
import os
from db import cleanup_expired_sessions
from dotenv import load_dotenv
load_dotenv(override=True)


BACKEND_PORT = int(8089)

# 设置后端API基础URL，确保图片URL构建正确
# 轻量级后端固定使用8089端口，不受外部环境变量影响
os.environ["FASTAPI_BASE"] = f"http://localhost:{BACKEND_PORT}"
print(f"🔧 轻量级后端固定设置 FASTAPI_BASE = {os.environ['FASTAPI_BASE']}")

# 全局变量保存OCR服务/进程句柄
ocr_service = None
ocr_process_holder = [None]  # 使用容器避免对全局名重新赋值

def signal_handler(signum, frame):
    """信号处理函数 - 优雅关闭服务"""
    print(f"\n 收到信号 {signum}，正在关闭服务...")
    print(" 正在退出...")
    sys.exit(0)


# 注册信号处理器
signal.signal(signal.SIGINT, signal_handler)  # Ctrl+C
signal.signal(signal.SIGTERM, signal_handler)  # 终止信号

if __name__ == "__main__":
    try:
        print(" 正在启动服务...")
        print(" 使用 Ctrl+C 可以关闭服务")

        # 启动前清理一次过期会话（仅一次）
        try:
            deleted_count = cleanup_expired_sessions()
            if deleted_count:
                print(f"🧹 启动时清理过期会话: {deleted_count} 条")
        except Exception as e:
            print(f"⚠️ 启动时清理过期会话失败: {e}")

        uvicorn.run(
            "backend.main_off:app",
            host="0.0.0.0",
            port=BACKEND_PORT,
            reload=False,
            workers=int(os.environ.get("BACKEND_WORKERS", 1)),
        )
    except KeyboardInterrupt:
        print("\n 用户请求中断，正在关闭服务...")
        signal_handler(signal.SIGINT, None)
    except Exception as e:
        print(f"启动后端服务失败: {e}")
        if ocr_service:
            try:
                ocr_service.stop_service()
            except:
                pass
        sys.exit(1)