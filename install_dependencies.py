import subprocess
import sys

def install_package(package):
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", package])
        print(f"✓ {package} 安装成功")
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ {package} 安装失败: {e}")
        return False

if __name__ == "__main__":
    packages = [
        "flask-socketio",
        "python-socketio",
        "eventlet"
    ]
    
    print("开始安装 WebSocket 相关依赖...")
    for package in packages:
        install_package(package)
    
    print("\n安装完成！")
