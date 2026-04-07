import os

class Config:
    # 密钥：从环境变量读取，若无则使用默认值（生产环境务必设置）
    SECRET_KEY = os.getenv("BREAKFAST_SECRET_KEY", "breakfast_system_v3.0_final_dev")

    # 服务器配置
    HOST = os.getenv("FLASK_HOST", "0.0.0.0")
    PORT = int(os.getenv("FLASK_PORT", 5000))

    # 数据库文件路径
    DB_FILE = os.getenv("DB_FILE_PATH", "breakfast_system.db")

    # 调试模式（生产环境应设为 False）
    DEBUG = os.getenv("FLASK_DEBUG", "False").lower() == "true"

    # 默认管理员密码（首次启动后建议立即修改）
    DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PWD", "Admin@123456")

    # 密码策略（可集中管理）
    PASSWORD_MIN_LENGTH = 8
    PASSWORD_REQUIRE_UPPER = True
    PASSWORD_REQUIRE_LOWER = True
    PASSWORD_REQUIRE_DIGIT = True