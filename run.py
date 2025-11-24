#!/usr/bin/env python3
"""
成人高考智慧阅卷系统启动脚本
"""
import subprocess
import sys
import os
from pathlib import Path
import socket
from dotenv import load_dotenv

# 首先加载环境变量
project_root = Path(__file__).parent
load_dotenv(project_root / ".env")

# 将项目根目录添加到Python路径
# 这样可以确保在任何地方运行脚本时都能正确导入模块
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))


def find_free_port(start_port=8501, max_ports=50):
    """
    查找一个空闲的端口。
    """
    for port in range(start_port, start_port + max_ports):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                # 设置端口可重用，避免TIME_WAIT状态影响
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                # 设置超时避免卡死
                s.settimeout(1.0)
                # 尝试绑定端口，如果成功则端口可用
                s.bind(('localhost', port))
                return port
        except (OSError, socket.timeout):
            # 端口被占用或超时，继续尝试下一个
            continue
    print(f" 在范围 {start_port}-{start_port+max_ports} 内未找到可用端口。")
    return None

def run_app():
    print("\n 启动成人高考智慧阅卷系统...")

    # 优先使用环境变量 FRONT_PORT，其次动态选择端口
    env_port = os.getenv("FRONT_PORT")
    if env_port and str(env_port).isdigit():
        port = int(env_port)
        print(f"✅ 将使用端口 {port}。")
    else:
        print(" 正在为您寻找可用端口...")
        port = find_free_port()
    if port is None:
        print(" 启动失败：未找到可用端口。")
        return

    print(f"✅ 将使用端口 {port}。")

    app_file = project_root / '智慧阅卷-登录.py'
    try:
        # 使用 os.chdir 确保streamlit在正确的项目根目录运行
        os.chdir(project_root)

        print("\n 系统准备就绪！")
        print(" 您可以通过浏览器访问系统。")
        print(f" 本机访问: http://localhost:{port}")
        # 获取本机IP
        try:
            hostname = socket.gethostname()
            ip_address = socket.gethostbyname(hostname)
            print(f" LAN 访问: http://{ip_address}:{port}")
        except socket.gaierror:
             print(" 无法获取局域网IP，请手动查询。")
        print("-" * 50)

        command = [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(app_file),
            "--server.address",
            "0.0.0.0",
            "--server.port",
            str(port)
        ]
        subprocess.run(command, check=True)

    except Exception as e:
        print(f" 启动失败: {e}")

def main():
    """主函数"""
    print("=" * 50)
    print(" 成人高考智慧阅卷系统")
    print("=" * 50)

    # 启动应用
    run_app()

if __name__ == "__main__":
    main() 
