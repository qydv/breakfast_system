import sqlite3
from flask import g
from config import Config
import os
from datetime import datetime

def get_db():
    """获取数据库连接，添加异常处理"""
    db = getattr(g, '_database', None)
    if db is None:
        try:
            # 确保数据库目录存在
            db_dir = os.path.dirname(Config.DB_FILE)
            if db_dir and not os.path.exists(db_dir):
                os.makedirs(db_dir)

            db = g._database = sqlite3.connect(Config.DB_FILE)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
        except sqlite3.OperationalError as e:
            print(f"数据库连接失败: {e}")
            raise
    return db

def close_db(e=None):
    db = g.pop('_database', None)
    if db is not None:
        db.close()

def init_db(app):
    """初始化数据库，添加事务回滚"""
    with app.app_context():
        db = get_db()
        cursor = db.cursor()
        try:
            # ---------- 创建表（原结构不变）----------
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    pwd TEXT NOT NULL,
                    role TEXT NOT NULL,
                    status TEXT NOT NULL,
                    realname TEXT,
                    phone TEXT,
                    balance REAL DEFAULT 0.0,
                    is_super_admin INTEGER DEFAULT 0
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS dishes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    price REAL NOT NULL,
                    is_online INTEGER DEFAULT 1,
                    daily_limit INTEGER DEFAULT -1,
                    create_time TEXT NOT NULL,
                    image TEXT
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS orders (
                    order_no TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    dish_id INTEGER NOT NULL,
                    dish_name TEXT NOT NULL,
                    price REAL NOT NULL,
                    status TEXT NOT NULL,
                    create_time TEXT NOT NULL,
                    confirm_time TEXT,
                    cancel_time TEXT,
                    order_date TEXT NOT NULL,
                    FOREIGN KEY(username) REFERENCES users(username),
                    FOREIGN KEY(dish_id) REFERENCES dishes(id)
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS recharge_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    amount REAL NOT NULL,
                    type TEXT NOT NULL,
                    operator TEXT,
                    time TEXT NOT NULL,
                    FOREIGN KEY(username) REFERENCES users(username)
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS operation_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    operator TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target TEXT,
                    detail TEXT,
                    time TEXT NOT NULL
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS daily_stock (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    dish_id INTEGER NOT NULL,
                    order_date TEXT NOT NULL,
                    sold_count INTEGER DEFAULT 0,
                    UNIQUE(dish_id, order_date),
                    FOREIGN KEY(dish_id) REFERENCES dishes(id)
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS balance_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    amount REAL NOT NULL,
                    balance_after REAL NOT NULL,
                    type TEXT NOT NULL,
                    description TEXT,
                    related_order TEXT,
                    create_time TEXT NOT NULL,
                    FOREIGN KEY(username) REFERENCES users(username)
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS dish_ratings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    dish_id INTEGER NOT NULL,
                    order_no TEXT NOT NULL,
                    rating INTEGER NOT NULL,
                    comment TEXT,
                    create_time TEXT NOT NULL,
                    FOREIGN KEY(username) REFERENCES users(username),
                    FOREIGN KEY(dish_id) REFERENCES dishes(id),
                    FOREIGN KEY(order_no) REFERENCES orders(order_no)
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS user_favorites (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    dish_id INTEGER NOT NULL,
                    create_time TEXT NOT NULL,
                    UNIQUE(username, dish_id),
                    FOREIGN KEY(username) REFERENCES users(username),
                    FOREIGN KEY(dish_id) REFERENCES dishes(id)
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    type TEXT DEFAULT 'system',
                    is_read INTEGER DEFAULT 0,
                    create_time TEXT NOT NULL,
                    FOREIGN KEY(username) REFERENCES users(username)
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS announcements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    is_active INTEGER DEFAULT 1,
                    create_time TEXT NOT NULL
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS pickup_codes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_no TEXT NOT NULL,
                    pickup_code TEXT NOT NULL UNIQUE,
                    is_used INTEGER DEFAULT 0,
                    create_time TEXT NOT NULL,
                    used_time TEXT,
                    FOREIGN KEY(order_no) REFERENCES orders(order_no)
                )
            ''')

            # ---------- 迁移：为旧表添加缺失的列 ----------
            # 1. users 表：is_super_admin 和 create_time
            cursor.execute("PRAGMA table_info(users)")
            columns = [col[1] for col in cursor.fetchall()]
            if 'is_super_admin' not in columns:
                cursor.execute("ALTER TABLE users ADD COLUMN is_super_admin INTEGER DEFAULT 0")
                print("✅ 为 users 表添加 is_super_admin 列")
            if 'create_time' not in columns:
                cursor.execute("ALTER TABLE users ADD COLUMN create_time TEXT")
                # 为已有数据设置默认值（使用当前时间）
                cursor.execute("UPDATE users SET create_time = datetime('now') WHERE create_time IS NULL")
                print("✅ 为 users 表添加 create_time 列")

            # 2. orders 表：order_date
            cursor.execute("PRAGMA table_info(orders)")
            columns = [col[1] for col in cursor.fetchall()]
            if 'order_date' not in columns:
                cursor.execute("ALTER TABLE orders ADD COLUMN order_date TEXT")
                cursor.execute("UPDATE orders SET order_date = DATE(create_time) WHERE order_date IS NULL")
                print("✅ 为 orders 表添加 order_date 列")

            # 3. dishes 表：daily_limit
            cursor.execute("PRAGMA table_info(dishes)")
            columns = [col[1] for col in cursor.fetchall()]
            if 'daily_limit' not in columns:
                cursor.execute("ALTER TABLE dishes ADD COLUMN daily_limit INTEGER DEFAULT -1")
                print("✅ 为 dishes 表添加 daily_limit 列")
            if 'image' not in columns:
                cursor.execute("ALTER TABLE dishes ADD COLUMN image TEXT")
                print("✅ 为 dishes 表添加 image 列")

            # ---------- 创建索引 ----------
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_orders_username ON orders(username)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_orders_order_date ON orders(order_date)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_daily_stock ON daily_stock(dish_id, order_date)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_operation_logs_time ON operation_logs(time)")
            db.commit()

            # ---------- 插入默认数据 ----------
            from utils import pwd_md5
            # 超级管理员
            cursor.execute("SELECT * FROM users WHERE username = 'admin'")
            if not cursor.fetchone():
                cursor.execute(
                    "INSERT INTO users (username, pwd, role, status, realname, phone, balance, is_super_admin, create_time) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    ('admin', pwd_md5(Config.DEFAULT_ADMIN_PASSWORD), 'admin', 'enabled', '超级管理员', '13800000000', 0.0, 1, datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
                )
                print("✅ 超级管理员 admin 创建")

            # 默认系统设置
            default_settings = [
                ('bookable_start_time', '06:00'),
                ('bookable_end_time', '09:00'),
                ('announcement', '欢迎使用早餐预定系统！预订时间：每日6:00-9:00，取餐时间：7:30-9:30'),
                ('take_address', '公司一楼前台'),
                ('take_time_desc', '07:30-09:30可取餐'),
                ('register_gift_amount', '10.0'),
                ('password_min_length', '8'),
                ('password_require_upper', '1'),
                ('password_require_lower', '1'),
                ('password_require_digit', '1')
            ]
            for key, value in default_settings:
                cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, value))

            # 默认菜品
            cursor.execute("SELECT COUNT(*) as count FROM dishes")
            if cursor.fetchone()['count'] == 0:
                from datetime import datetime
                default_dishes = [
                    ('鲜肉包子套餐', '包子类', 5.0, 1, 50, datetime.now().strftime('%Y-%m-%d %H:%M'), None),
                    ('皮蛋瘦肉粥套餐', '粥品类', 4.0, 1, 30, datetime.now().strftime('%Y-%m-%d %H:%M'), None),
                    ('豆浆油条经典餐', '经典组合', 3.0, 1, 40, datetime.now().strftime('%Y-%m-%d %H:%M'), None),
                    ('全麦三明治套餐', '西式早餐', 6.0, 1, 20, datetime.now().strftime('%Y-%m-%d %H:%M'), None),
                    ('鸡蛋灌饼套餐', '饼类', 4.5, 1, 35, datetime.now().strftime('%Y-%m-%d %H:%M'), None),
                    ('小米南瓜粥套餐', '粥品类', 3.5, 1, 25, datetime.now().strftime('%Y-%m-%d %H:%M'), None),
                    ('牛肉馅饼套餐', '饼类', 6.5, 1, 30, datetime.now().strftime('%Y-%m-%d %H:%M'), None),
                    ('蔬菜沙拉套餐', '轻食健康', 8.0, 1, 15, datetime.now().strftime('%Y-%m-%d %H:%M'), None),
                    ('牛奶面包套餐', '西式早餐', 5.5, 1, 25, datetime.now().strftime('%Y-%m-%d %H:%M'), None),
                    ('八宝粥套餐', '粥品类', 4.0, 1, 30, datetime.now().strftime('%Y-%m-%d %H:%M'), None),
                    ('煎饼果子套餐', '饼类', 5.0, 1, 40, datetime.now().strftime('%Y-%m-%d %H:%M'), None),
                    ('酸奶水果套餐', '轻食健康', 7.5, 1, 20, datetime.now().strftime('%Y-%m-%d %H:%M'), None),
                ]
                for dish in default_dishes:
                    cursor.execute(
                        "INSERT INTO dishes (name, category, price, is_online, daily_limit, create_time, image) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        dish
                    )

            db.commit()
            print("✅ 数据库初始化完成！")
        except Exception as e:
            db.rollback()
            print(f"❌ 数据库初始化失败: {e}")
            raise