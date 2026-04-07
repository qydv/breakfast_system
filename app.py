from flask import Flask, jsonify, render_template, request, redirect, url_for, session
from config import Config
from models import init_db, close_db
# from websocket_server import socketio  # 暂时禁用 WebSocket
import logging

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("app.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.secret_key = Config.SECRET_KEY

    # 初始化数据库
    with app.app_context():
        try:
            init_db(app)
        except Exception as e:
            logger.error(f"数据库初始化失败: {e}")
            raise

    # 注册蓝图
    from blueprints.auth import auth_bp
    from blueprints.admin import admin_bp
    from blueprints.user import user_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(user_bp, url_prefix='/user')

    # ---------- 根路由（修复 404）----------
    @app.route('/')
    def index():
        if 'user' in session:
            if session.get('role') == 'admin':
                return redirect(url_for('admin.index'))
            else:
                return redirect(url_for('user.home'))
        return redirect(url_for('auth.login'))

    # ---------- 全局异常处理 ----------
    @app.errorhandler(Exception)
    def handle_exception(e):
        logger.error(f"未捕获异常: {str(e)}", exc_info=True)
        if request.is_json:
            return jsonify({"code": 500, "msg": "服务器内部错误", "error": str(e)}), 500
        # 尝试渲染错误页面，如果模板不存在则返回简单文本
        try:
            return render_template("error.html", error=str(e)), 500
        except:
            return f"<h1>500 内部错误</h1><p>{str(e)}</p>", 500

    @app.errorhandler(404)
    def handle_404(e):
        logger.warning(f"404错误: {request.url}")
        if request.is_json:
            return jsonify({"code": 404, "msg": "资源不存在"}), 404
        try:
            return render_template("404.html"), 404
        except:
            return "<h1>404 页面未找到</h1>", 404

    # 关闭数据库连接
    app.teardown_appcontext(close_db)

    # 初始化 SocketIO (暂时禁用)
    # socketio.init_app(app)

    return app

if __name__ == '__main__':
    app = create_app()
    logger.info(f"启动应用，监听 {Config.HOST}:{Config.PORT}，调试模式: {Config.DEBUG}")
    # socketio.run(app, host=Config.HOST, port=Config.PORT, debug=Config.DEBUG, allow_unsafe_werkzeug=True)
    app.run(host=Config.HOST, port=Config.PORT, debug=Config.DEBUG)