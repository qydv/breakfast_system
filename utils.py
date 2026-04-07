import hashlib
import re
from datetime import datetime, date, timedelta
from models import get_db
import sqlite3

def pwd_md5(pwd):
    return hashlib.md5(pwd.encode("utf-8")).hexdigest()

def validate_password(password):
    """验证密码强度，从数据库读取规则"""
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT value FROM settings WHERE key = 'password_min_length'")
        min_len = int(cursor.fetchone()['value'])
        cursor.execute("SELECT value FROM settings WHERE key = 'password_require_upper'")
        require_upper = cursor.fetchone()['value'] == '1'
        cursor.execute("SELECT value FROM settings WHERE key = 'password_require_lower'")
        require_lower = cursor.fetchone()['value'] == '1'
        cursor.execute("SELECT value FROM settings WHERE key = 'password_require_digit'")
        require_digit = cursor.fetchone()['value'] == '1'
        if len(password) < min_len:
            return False, f"密码长度不能少于 {min_len} 位"
        if require_upper and not re.search(r'[A-Z]', password):
            return False, "密码必须包含至少一个大写字母"
        if require_lower and not re.search(r'[a-z]', password):
            return False, "密码必须包含至少一个小写字母"
        if require_digit and not re.search(r'\d', password):
            return False, "密码必须包含至少一个数字"
        return True, ""
    except sqlite3.Error as e:
        print(f"验证密码失败: {e}")
        return False, "系统错误，请稍后重试"

def is_bookable_time():
    """判断当前是否在可预订时段内"""
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT value FROM settings WHERE key = 'bookable_start_time'")
        start_time = cursor.fetchone()['value']
        cursor.execute("SELECT value FROM settings WHERE key = 'bookable_end_time'")
        end_time = cursor.fetchone()['value']
        now = datetime.now()
        current_time = now.strftime("%H:%M")
        return start_time <= current_time <= end_time
    except sqlite3.Error as e:
        print(f"检查可预订时间失败: {e}")
        return False

def get_user_balance(username):
    """获取用户余额"""
    if not isinstance(username, str) or not username.strip():
        raise ValueError("用户名必须为非空字符串")
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT balance FROM users WHERE username = ?", (username,))
        row = cursor.fetchone()
        return float(row['balance']) if row else 0.0
    except sqlite3.Error as e:
        print(f"查询用户余额失败: {e}")
        return 0.0

def update_user_balance(username, amount, operation='add'):
    """更新用户余额（带事务和参数校验，兼容sub别名）"""
    if not isinstance(username, str) or not username.strip():
        raise ValueError("用户名必须为非空字符串")
    if not isinstance(amount, (int, float)) or amount <= 0:
        raise ValueError("金额必须为正数")
    # 增加sub别名兼容，符合常规开发习惯
    if operation not in ('add', 'subtract', 'sub'):
        raise ValueError("操作类型必须是 'add' 或 'subtract/sub'")
    db = get_db()
    cursor = db.cursor()
    try:
        # 加锁查询
        cursor.execute("SELECT balance FROM users WHERE username = ?", (username,))
        row = cursor.fetchone()
        if not row:
            return None
        old_balance = float(row['balance'])
        # 兼容add/sub/subtract三种操作类型
        new_balance = old_balance + amount if operation == 'add' else old_balance - amount
        if new_balance < 0:
            raise ValueError("余额不足")
        cursor.execute("UPDATE users SET balance = ? WHERE username = ?", (new_balance, username))
        db.commit()
        return new_balance
    except sqlite3.Error as e:
        db.rollback()
        print(f"更新用户余额失败: {e}")
        return None
    except ValueError as e:
        db.rollback()
        print(f"参数错误: {e}")
        return None

def get_total_income():
    """获取已完成订单总收入"""
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT SUM(price) as total FROM orders WHERE status = 'completed'")
        row = cursor.fetchone()
        return float(row['total']) if row['total'] else 0.0
    except sqlite3.Error as e:
        print(f"查询总收入失败: {e}")
        return 0.0

def log_operation(operator, action, target=None, detail=None):
    """记录操作日志"""
    if not isinstance(operator, str) or not operator.strip():
        raise ValueError("操作人不能为空")
    if not isinstance(action, str) or not action.strip():
        raise ValueError("操作类型不能为空")
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "INSERT INTO operation_logs (operator, action, target, detail, time) VALUES (?, ?, ?, ?, ?)",
            (operator, action, target, detail, datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        )
        db.commit()
        return True
    except sqlite3.Error as e:
        db.rollback()
        print(f"记录日志失败: {e}")
        return False

def is_super_admin(username):
    """判断是否为超级管理员"""
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT is_super_admin FROM users WHERE username = ?", (username,))
        row = cursor.fetchone()
        return row and row['is_super_admin'] == 1
    except sqlite3.Error as e:
        print(f"查询超级管理员失败: {e}")
        return False

def check_dish_available(dish_id, order_date):
    """检查菜品当日是否可预订（库存）"""
    if not isinstance(dish_id, int) or dish_id <= 0:
        raise ValueError("菜品ID必须为正整数")
    if not isinstance(order_date, str) or len(order_date) != 10:
        raise ValueError("日期格式必须为YYYY-MM-DD")
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT daily_limit FROM dishes WHERE id = ? AND is_online = 1", (dish_id,))
        dish = cursor.fetchone()
        if not dish:
            return False, "菜品不存在或已下架"
        daily_limit = dish['daily_limit']
        if daily_limit == -1:
            return True, ""
        cursor.execute("SELECT sold_count FROM daily_stock WHERE dish_id = ? AND order_date = ?", (dish_id, order_date))
        stock = cursor.fetchone()
        sold = stock['sold_count'] if stock else 0
        if sold >= daily_limit:
            return False, "今日已售罄"
        return True, ""
    except sqlite3.Error as e:
        print(f"检查菜品库存失败: {e}")
        return False, "系统错误，请稍后重试"

def update_daily_stock(dish_id, order_date, increment=1):
    """更新每日销量（支持正负增量）"""
    if not isinstance(dish_id, int) or dish_id <= 0:
        raise ValueError("菜品ID必须为正整数")
    if not isinstance(order_date, str) or len(order_date) != 10:
        raise ValueError("日期格式必须为YYYY-MM-DD")
    if not isinstance(increment, int):
        raise ValueError("增量必须为整数")
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "INSERT INTO daily_stock (dish_id, order_date, sold_count) VALUES (?, ?, ?) "
            "ON CONFLICT(dish_id, order_date) DO UPDATE SET sold_count = MAX(0, sold_count + ?)",
            (dish_id, order_date, increment, increment)
        )
        db.commit()
        return True
    except sqlite3.Error as e:
        db.rollback()
        print(f"更新每日库存失败: {e}")
        return False

def try_reserve_stock(dish_id, order_date):
    """原子性检查并预留库存，返回(成功与否, 错误信息)"""
    if not isinstance(dish_id, int) or dish_id <= 0:
        raise ValueError("菜品ID必须为正整数")
    if not isinstance(order_date, str) or len(order_date) != 10:
        raise ValueError("日期格式必须为YYYY-MM-DD")
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT daily_limit FROM dishes WHERE id = ? AND is_online = 1", (dish_id,))
        dish = cursor.fetchone()
        if not dish:
            return False, "菜品不存在或已下架"
        daily_limit = dish['daily_limit']
        if daily_limit == -1:
            cursor.execute(
                "INSERT INTO daily_stock (dish_id, order_date, sold_count) VALUES (?, ?, 1) "
                "ON CONFLICT(dish_id, order_date) DO UPDATE SET sold_count = sold_count + 1",
                (dish_id, order_date)
            )
            db.commit()
            return True, ""
        cursor.execute(
            "INSERT INTO daily_stock (dish_id, order_date, sold_count) VALUES (?, ?, 1) "
            "ON CONFLICT(dish_id, order_date) DO UPDATE SET sold_count = sold_count + 1 "
            "WHERE sold_count < ?",
            (dish_id, order_date, daily_limit)
        )
        if cursor.rowcount == 0:
            cursor.execute("SELECT sold_count FROM daily_stock WHERE dish_id = ? AND order_date = ?", (dish_id, order_date))
            stock = cursor.fetchone()
            sold = stock['sold_count'] if stock else 0
            if sold >= daily_limit:
                return False, "今日已售罄"
            return False, "库存预留失败，请重试"
        db.commit()
        return True, ""
    except sqlite3.Error as e:
        db.rollback()
        print(f"预留库存失败: {e}")
        return False, "系统错误，请稍后重试"

def get_order_statistics(days=7):
    """获取最近days天的订单统计"""
    db = get_db()
    cursor = db.cursor()
    try:
        end_date = date.today()
        start_date = end_date - timedelta(days=days-1)
        cursor.execute('''
            SELECT order_date, COUNT(*) as count, SUM(price) as total
            FROM orders
            WHERE order_date >= ? AND order_date <= ? AND status = 'completed'
            GROUP BY order_date
            ORDER BY order_date
        ''', (start_date.isoformat(), end_date.isoformat()))
        rows = cursor.fetchall()
        data_dict = {row['order_date']: {'count': row['count'], 'total': float(row['total'] or 0)} for row in rows}
        data = []
        for i in range(days):
            d = (start_date + timedelta(days=i)).isoformat()
            if d in data_dict:
                data.append({'date': d, 'count': data_dict[d]['count'], 'total': data_dict[d]['total']})
            else:
                data.append({'date': d, 'count': 0, 'total': 0.0})
        return data
    except sqlite3.Error as e:
        print(f"获取订单统计失败: {e}")
        return []

def get_popular_dishes(limit=5):
    """获取热门菜品销量"""
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute('''
            SELECT dish_name, COUNT(*) as cnt FROM orders WHERE status = 'completed'
            GROUP BY dish_name ORDER BY cnt DESC LIMIT ?
        ''', (limit,))
        return [dict(row) for row in cursor.fetchall()]
    except sqlite3.Error as e:
        print(f"获取热门菜品失败: {e}")
        return []

def create_notification(username, title, content, notification_type='system'):
    """创建用户通知"""
    if not isinstance(username, str) or not username.strip():
        raise ValueError("用户名必须为非空字符串")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("通知标题不能为空")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("通知内容不能为空")
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "INSERT INTO notifications (username, title, content, type, is_read, create_time) VALUES (?, ?, ?, ?, 0, ?)",
            (username, title, content, notification_type, datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        )
        db.commit()
        return True
    except sqlite3.Error as e:
        db.rollback()
        print(f"创建通知失败: {e}")
        return False

def add_balance_record(username, amount, balance_after, record_type, description=None, related_order=None):
    """添加余额变动记录"""
    if not isinstance(username, str) or not username.strip():
        raise ValueError("用户名必须为非空字符串")
    if not isinstance(amount, (int, float)):
        raise ValueError("金额必须为数字")
    if not isinstance(balance_after, (int, float)):
        raise ValueError("变动后余额必须为数字")
    if not isinstance(record_type, str) or not record_type.strip():
        raise ValueError("记录类型不能为空")
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "INSERT INTO balance_records (username, amount, balance_after, type, description, related_order, create_time) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (username, amount, balance_after, record_type, description, related_order, datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        )
        db.commit()
        return True
    except sqlite3.Error as e:
        db.rollback()
        print(f"添加余额记录失败: {e}")
        return False

def get_unread_notification_count(username):
    """获取用户未读通知数量"""
    if not isinstance(username, str) or not username.strip():
        return 0
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT COUNT(*) as count FROM notifications WHERE username = ? AND is_read = 0", (username,))
        row = cursor.fetchone()
        return row['count'] if row else 0
    except sqlite3.Error as e:
        print(f"获取未读通知数量失败: {e}")
        return 0