#!/usr/bin/env python3
"""
成人高考智慧阅卷系统启动脚本
"""
import subprocess
import sys
import os
from pathlib import Path
import socket

# 将项目根目录添加到Python路径
# 这样可以确保在任何地方运行脚本时都能正确导入模块
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

def get_free_gpu(memory_threshold_mb=500):
    """
    查找一个显存占用低于阈值的空闲GPU。
    如果没有安装pynvml或NVIDIA驱动，则返回None。
    """
    try:
        from pynvml import nvmlInit, nvmlDeviceGetCount, nvmlDeviceGetHandleByIndex, nvmlDeviceGetMemoryInfo, nvmlShutdown
        nvmlInit()
        device_count = nvmlDeviceGetCount()
        available_gpus = []
        for i in range(device_count):
            handle = nvmlDeviceGetHandleByIndex(i)
            mem_info = nvmlDeviceGetMemoryInfo(handle)
            if mem_info.used / (1024**2) < memory_threshold_mb:
                available_gpus.append((i, mem_info.used))
        
        if not available_gpus:
            print("⚠️ 未找到完全空闲的GPU，将选择当前显存使用最低的GPU。")
            # 如果没有低于阈值的，就找一个相对最空闲的
            min_mem_usage = float('inf')
            best_gpu = 0
            for i in range(device_count):
                handle = nvmlDeviceGetHandleByIndex(i)
                mem_info = nvmlDeviceGetMemoryInfo(handle)
                if mem_info.used < min_mem_usage:
                    min_mem_usage = mem_info.used
                    best_gpu = i
            nvmlShutdown()
            return best_gpu

        # 返回显存使用最小的那个空闲GPU
        best_gpu = min(available_gpus, key=lambda x: x[1])
        nvmlShutdown()
        return best_gpu[0]
        
    except Exception as e:
        print(f"ℹ️  无法检查GPU状态 ({e})。将不指定GPU，由torch自行选择。")
        return None

def find_free_port(start_port=8501, max_ports=50):
    """
    查找一个空闲的端口。
    """
    for port in range(start_port, start_port + max_ports):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(('localhost', port)) != 0:
                return port
    print(f"❌ 在范围 {start_port}-{start_port+max_ports} 内未找到可用端口。")
    return None

def check_requirements():
    """检查环境和依赖"""
    print("🔍 检查运行环境...")

    # 检查.env文件
    env_file = project_root / '.env'
    example_env_file = project_root / '.env.example'
    if not env_file.exists():
        if example_env_file.exists():
            print(f"⚠️  未找到.env文件，将从.env.example创建。")
            import shutil
            shutil.copy(example_env_file, env_file)
            print("✅ 已创建.env文件，请打开并填入你的DEEPSEEK_API_KEY。")
            # 首次创建时，提示用户后可以继续，但后续步骤可能会因缺少key而失败
        else:
            print("❌ 未找到.env或.env.example文件。请创建一个.env文件并配置API密钥。")
            return False

    # 检查data目录
    data_dir = project_root / 'data'
    if not data_dir.exists():
        print("📁 创建data目录...")
        data_dir.mkdir(exist_ok=True)

    # 检查试卷文件
    json_files = list(data_dir.glob('*.json'))
    if not json_files:
        print("ℹ️  data目录中未找到试卷配置文件。")
    else:
        print(f"✅ 找到 {len(json_files)} 个试卷配置文件。")

    print("✅ 环境检查完成。")
    return True

# def install_dependencies():
#     """安装依赖"""
#     print("📦 正在检查并安装依赖包...")
#     requirements_file = project_root / 'requirements.txt'
#     try:
#         subprocess.check_call(
#             [sys.executable, "-m", "pip", "install", "-r", str(requirements_file)],
#             stdout=subprocess.DEVNULL, # 隐藏成功的输出
#             stderr=subprocess.PIPE
#         )
#         print("✅ 依赖安装完成。")
#         return True
#     except subprocess.CalledProcessError as e:
#         print(f"❌ 依赖安装失败: {e.stderr.decode()}")
#         return False

def run_app():
    """启动应用"""
    print("\n�� 启动成人高考智慧阅卷系统...")

    # 动态选择GPU
    print("🔍 正在为您选择最佳GPU...")
    gpu_id = get_free_gpu()
    if gpu_id is not None:
        print(f"✅ 将使用 GPU {gpu_id}。")
        os.environ['CUDA_VISIBLE_DEVICES'] = str(gpu_id)
    else:
        print("ℹ️  将由系统自动分配GPU。")

    # 动态选择端口
    print("🔍 正在为您寻找可用端口...")
    port = find_free_port()
    if port is None:
        print("❌ 启动失败：未找到可用端口。")
        return

    print(f"✅ 将使用端口 {port}。")

    app_file = project_root / '智慧阅卷.py'
    try:
        # 使用 os.chdir 确保streamlit在正确的项目根目录运行
        os.chdir(project_root)

        print("\n🎉 系统准备就绪！")
        print("📱 您可以通过浏览器访问系统。")
        print(f"🌐 本机访问: http://localhost:{port}")
        # 获取本机IP
        try:
            hostname = socket.gethostname()
            ip_address = socket.gethostbyname(hostname)
            print(f" LAN 访问: http://{ip_address}:{port}")
        except socket.gaierror:
             print("⚠️ 无法获取局域网IP，请手动查询。")
        print("-" * 50)


        subprocess.run(
            [
                sys.executable, "-m", "streamlit", "run", str(app_file),
                "--server.address", "0.0.0.0",
                "--server.port", str(port)
            ],
            check=True
        )
    except KeyboardInterrupt:
        print("\n👋 系统已关闭。")
    except Exception as e:
        print(f"❌ 启动失败: {e}")

def main():
    """主函数"""
    print("=" * 50)
    print("🎓 成人高考智慧阅卷系统")
    print("=" * 50)

    # 检查环境
    if not check_requirements():
        print("\n❌ 环境检查失败，请解决上述问题后重试。")
        return

    # # 安装依赖
    # if not install_dependencies():
    #     print("\n❌ 依赖安装失败，请检查您的pip和Python环境。")
    #     return

    # 启动应用
    run_app()

if __name__ == "__main__":
    main() 