from flask import Blueprint, render_template, request, redirect, url_for, flash, session, make_response, jsonify
from models import get_db
from utils import (
    get_order_statistics, get_popular_dishes, is_super_admin, log_operation,
    update_user_balance, get_total_income, pwd_md5, check_dish_available,
    update_daily_stock
)
# from websocket_server import notify_order_confirmed  # 暂时禁用 WebSocket
import csv
from io import StringIO
import secrets
import string
from datetime import datetime, date, timedelta
import os
from werkzeug.utils import secure_filename

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

# ---------- 首页 ----------
@admin_bp.route('/')
def index():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))

    db = get_db()
    cursor = db.cursor()

    # ---------- 原有统计 ----------
    cursor.execute('''
        SELECT
            (SELECT COUNT(*) FROM users WHERE role = 'user') AS total_users,
            (SELECT COUNT(*) FROM dishes) AS total_dishes,
            (SELECT COUNT(*) FROM dishes WHERE is_online = 1) AS online_dishes,
            (SELECT COUNT(*) FROM orders) AS total_orders,
            (SELECT COUNT(*) FROM orders WHERE status = 'pending') AS pending_orders,
            (SELECT SUM(amount) FROM recharge_records) AS total_recharge,
            (SELECT SUM(price) FROM orders WHERE status = 'completed') AS total_income
    ''')
    overall_stats = cursor.fetchone()
    total_users = overall_stats['total_users'] or 0
    total_dishes = overall_stats['total_dishes'] or 0
    online_dishes = overall_stats['online_dishes'] or 0
    total_orders = overall_stats['total_orders'] or 0
    pending_orders = overall_stats['pending_orders'] or 0
    total_recharge = overall_stats['total_recharge'] or 0.0
    total_income = overall_stats['total_income'] or 0.0

    # ---------- 今日/昨日订单统计 ----------
    today_str = date.today().isoformat()
    yesterday_str = (date.today() - timedelta(days=1)).isoformat()

    cursor.execute('''
        SELECT COUNT(*) as count, COALESCE(SUM(price), 0) as total
        FROM orders WHERE order_date = ? AND status = 'completed'
    ''', (today_str,))
    today = cursor.fetchone()
    today_orders = today['count'] or 0
    today_sales = float(today['total'] or 0.0)

    cursor.execute('''
        SELECT COUNT(*) as count, COALESCE(SUM(price), 0) as total
        FROM orders WHERE order_date = ? AND status = 'completed'
    ''', (yesterday_str,))
    yesterday = cursor.fetchone()
    yesterday_orders = yesterday['count'] or 0
    yesterday_sales = float(yesterday['total'] or 0.0)

    if yesterday_orders == 0:
        order_trend = "↑ 0% 较昨日"
    else:
        rate = (today_orders - yesterday_orders) / yesterday_orders * 100
        order_trend = f"↑ {rate:.0f}% 较昨日" if rate >= 0 else f"↓ {abs(rate):.0f}% 较昨日"

    if yesterday_sales == 0:
        sales_trend = "↑ 0% 较昨日"
    else:
        rate = (today_sales - yesterday_sales) / yesterday_sales * 100
        sales_trend = f"↑ {rate:.0f}% 较昨日" if rate >= 0 else f"↓ {abs(rate):.0f}% 较昨日"

    # ---------- 今日新增菜品/用户 ----------
    cursor.execute('SELECT COUNT(*) FROM dishes WHERE DATE(create_time) = ?', (today_str,))
    new_dishes_today = cursor.fetchone()[0] or 0

    try:
        cursor.execute('SELECT COUNT(*) FROM users WHERE DATE(create_time) = ?', (today_str,))
        new_users_today = cursor.fetchone()[0] or 0
    except:
        new_users_today = 0

    # ---------- 图表数据 ----------
    stats = get_order_statistics(7)               # 返回 [{'date': '2026-03-14', 'count': 2, ...}, ...]
    popular_dishes = get_popular_dishes(5)        # 返回 [{'dish_name': '...', 'cnt': 10}, ...]

    # 提取图表的日期和订单数列表
    stats_dates = [s['date'] for s in stats]
    stats_counts = [s['count'] for s in stats]

    # 提取热门菜品的名称和数量（供图表切换用，可选）
    popular_names = [d['dish_name'] for d in popular_dishes]
    popular_counts = [d['cnt'] for d in popular_dishes]

    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    is_super = is_super_admin(session['user'])

    return render_template('admin/index.html',
                           total_users=total_users,
                           total_dishes=total_dishes,
                           online_dishes=online_dishes,
                           pending_orders=pending_orders,
                           total_orders=total_orders,
                           total_recharge=total_recharge,
                           total_income=total_income,
                           now=now,
                           is_super=is_super,
                           # 卡片数据
                           today_orders=today_orders,
                           yesterday_orders=yesterday_orders,
                           order_trend=order_trend,
                           today_sales=today_sales,
                           yesterday_sales=yesterday_sales,
                           sales_trend=sales_trend,
                           new_dishes_today=new_dishes_today,
                           new_users_today=new_users_today,
                           # 图表数据
                           stats_dates=stats_dates,
                           stats_counts=stats_counts,
                           popular_names=popular_names,
                           popular_counts=popular_counts,
                           # 热门菜品列表
                           popular_dishes=popular_dishes)

# ---------- 用户管理 ----------
@admin_bp.route('/users')
def users():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    is_super = is_super_admin(session['user'])
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM users WHERE role = 'user'")
    users = cursor.fetchall()
    return render_template('admin/users.html', users=users, is_super=is_super)

@admin_bp.route('/users/status', methods=['POST'])
def user_status():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    username = request.form.get('username', '').strip()
    target_status = request.form.get('status', '').strip()
    if username == 'admin':
        return redirect(url_for('admin.users'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("UPDATE users SET status = ? WHERE username = ?", (target_status, username))
    db.commit()
    log_operation(session['user'], '修改用户状态', username, f'新状态 {target_status}')
    return redirect(url_for('admin.users'))

@admin_bp.route('/users/reset_pwd', methods=['POST'])
def user_reset_pwd():
    if 'user' not in session or session.get('role') != 'admin' or not is_super_admin(session['user']):
        return redirect(url_for('auth.login'))
    username = request.form.get('username', '').strip()
    if username == 'admin':
        return redirect(url_for('admin.users'))
    alphabet = string.ascii_letters + string.digits
    new_password = ''.join(secrets.choice(alphabet) for _ in range(12))
    while not (any(c.islower() for c in new_password) and any(c.isupper() for c in new_password) and any(c.isdigit() for c in new_password)):
        new_password = ''.join(secrets.choice(alphabet) for _ in range(12))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("UPDATE users SET pwd = ? WHERE username = ?", (pwd_md5(new_password), username))
    db.commit()
    log_operation(session['user'], '重置密码', username, f'密码重置为随机密码')
    flash(f'用户 {username} 的密码已重置为: {new_password}，请立即告知用户并要求其首次登录后修改密码！此消息仅显示一次。')
    return redirect(url_for('admin.users'))

# ---------- 充值管理 ----------
@admin_bp.route('/recharge', methods=['GET', 'POST'])
def recharge():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    db = get_db()
    cursor = db.cursor()
    msg = ''
    selected_user = request.args.get('username', '')
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        amount = request.form.get('amount', '0').strip()
        if not username or not amount:
            msg = '请填写完整信息'
        else:
            try:
                amount_float = float(amount)
                if amount_float <= 0: raise ValueError
            except:
                msg = '充值金额必须是正数'
            else:
                new_balance = update_user_balance(username, amount_float, 'add')
                if new_balance is not None:
                    cursor.execute(
                        "INSERT INTO recharge_records (username, amount, type, operator, time) VALUES (?, ?, ?, ?, ?)",
                        (username, amount_float, 'admin_recharge', session.get('user'), datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
                    )
                    db.commit()
                    log_operation(session['user'], '充值', username, f'金额 {amount_float}')
                    return redirect(url_for('admin.recharge_records'))
                else:
                    msg = '用户不存在'
    cursor.execute("SELECT username, realname, balance FROM users WHERE role = 'user'")
    users = cursor.fetchall()
    return render_template('admin/recharge.html', users=users, selected_user=selected_user, msg=msg)

@admin_bp.route('/recharge/records')
def recharge_records():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM recharge_records ORDER BY time DESC")
    records = cursor.fetchall()
    cursor.execute("SELECT SUM(amount) as total FROM recharge_records")
    total_amount = cursor.fetchone()['total'] or 0.0
    return render_template('admin/recharge_records.html', records=records, total_amount=total_amount)

# ---------- 导出 ----------
@admin_bp.route('/export_orders')
def export_orders():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM orders ORDER BY create_time DESC")
    orders = cursor.fetchall()
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(['订单号', '用户名', '菜品', '金额', '状态', '下单时间', '确认时间', '取消时间'])
    for o in orders:
        writer.writerow([o['order_no'], o['username'], o['dish_name'], o['price'], o['status'], o['create_time'], o['confirm_time'] or '', o['cancel_time'] or ''])
    output.seek(0)
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv'
    response.headers['Content-Disposition'] = 'attachment; filename=orders.csv'
    log_operation(session['user'], '导出订单', None, '导出订单CSV')
    return response

@admin_bp.route('/export_recharges')
def export_recharges():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM recharge_records ORDER BY time DESC")
    records = cursor.fetchall()
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID', '用户名', '充值金额', '类型', '操作员', '充值时间'])
    for r in records:
        writer.writerow([r['id'], r['username'], r['amount'], r['type'], r['operator'] or '', r['time']])
    output.seek(0)
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv'
    response.headers['Content-Disposition'] = 'attachment; filename=recharges.csv'
    log_operation(session['user'], '导出充值记录', None, '导出充值CSV')
    return response

# ---------- 操作日志 ----------
@admin_bp.route('/logs/export_range', methods=['POST'])
def logs_export_range():
    if 'user' not in session or session.get('role') != 'admin' or not is_super_admin(session['user']):
        return redirect(url_for('auth.login'))
    start_date = request.form.get('start_date', '').strip()
    end_date = request.form.get('end_date', '').strip()
    if not start_date or not end_date:
        flash('请选择起始和结束日期')
        return redirect(url_for('admin.logs'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute('''
        SELECT * FROM operation_logs 
        WHERE DATE(time) >= ? AND DATE(time) <= ? 
        ORDER BY time DESC
    ''', (start_date, end_date))
    logs = cursor.fetchall()
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID', '操作者', '操作', '目标', '详情', '时间'])
    for log in logs:
        writer.writerow([log['id'], log['operator'], log['action'], log['target'] or '', log['detail'] or '', log['time']])
    output.seek(0)
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv'
    response.headers['Content-Disposition'] = f'attachment; filename=logs_{start_date}_to_{end_date}.csv'
    log_operation(session['user'], '导出日志', None, f'导出日期范围 {start_date} 至 {end_date}')
    return response

@admin_bp.route('/logs/clear_range', methods=['POST'])
def logs_clear_range():
    if 'user' not in session or session.get('role') != 'admin' or not is_super_admin(session['user']):
        return redirect(url_for('auth.login'))
    start_date = request.form.get('start_date', '').strip()
    end_date = request.form.get('end_date', '').strip()
    if not start_date or not end_date:
        flash('请选择起始和结束日期')
        return redirect(url_for('admin.logs'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute('''
        DELETE FROM operation_logs 
        WHERE DATE(time) >= ? AND DATE(time) <= ?
    ''', (start_date, end_date))
    deleted = cursor.rowcount
    db.commit()
    log_operation(session['user'], '清除日志', None, f'清除日期范围 {start_date} 至 {end_date}，共 {deleted} 条')
    flash(f'已清除 {deleted} 条日志记录')
    return redirect(url_for('admin.logs'))

@admin_bp.route('/logs/clear_all', methods=['POST'])
def logs_clear_all():
    if 'user' not in session or session.get('role') != 'admin' or not is_super_admin(session['user']):
        return redirect(url_for('auth.login'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("DELETE FROM operation_logs")
    db.commit()
    log_operation(session['user'], '清空日志', None, '清空所有操作日志')
    flash('已清空所有日志记录')
    return redirect(url_for('admin.logs'))

@admin_bp.route('/logs')
def logs():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    is_super = is_super_admin(session['user'])
    page = request.args.get('page', 1, type=int)
    per_page = 20
    offset = (page - 1) * per_page
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT COUNT(*) as count FROM operation_logs")
    total = cursor.fetchone()['count']
    cursor.execute("SELECT * FROM operation_logs ORDER BY time DESC LIMIT ? OFFSET ?", (per_page, offset))
    logs = cursor.fetchall()
    total_pages = (total + per_page - 1) // per_page

    today = date.today()
    default_start = (today - timedelta(days=7)).isoformat()
    default_end = today.isoformat()
    now = datetime.now()

    return render_template('admin/logs.html',
                           logs=logs,
                           total=total,
                           page=page,
                           total_pages=total_pages,
                           is_super=is_super,
                           default_start=default_start,
                           default_end=default_end,
                           now=now)

# ---------- 管理员管理 ----------
@admin_bp.route('/admins')
def admins():
    if 'user' not in session or session.get('role') != 'admin' or not is_super_admin(session['user']):
        return redirect(url_for('auth.login'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM users WHERE role = 'admin'")
    admins = cursor.fetchall()
    cursor.execute("SELECT username, realname FROM users WHERE role = 'user'")
    users = cursor.fetchall()
    return render_template('admin/admins.html', admins=admins, users=users)

@admin_bp.route('/admins/promote', methods=['POST'])
def promote_admin():
    if 'user' not in session or session.get('role') != 'admin' or not is_super_admin(session['user']):
        return redirect(url_for('auth.login'))
    username = request.form.get('username', '').strip()
    db = get_db()
    cursor = db.cursor()
    cursor.execute("UPDATE users SET role = 'admin', is_super_admin = 0 WHERE username = ? AND role = 'user'", (username,))
    if cursor.rowcount > 0:
        db.commit()
        log_operation(session['user'], '提升管理员', username, '用户被提升为普通管理员')
        flash(f'用户 {username} 已成为管理员')
    else:
        flash('操作失败：用户不存在或已是管理员')
    return redirect(url_for('admin.admins'))

@admin_bp.route('/admins/demote', methods=['POST'])
def demote_admin():
    if 'user' not in session or session.get('role') != 'admin' or not is_super_admin(session['user']):
        return redirect(url_for('auth.login'))
    username = request.form.get('username', '').strip()
    if username == 'admin':
        flash('不能降级超级管理员')
        return redirect(url_for('admin.admins'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("UPDATE users SET role = 'user', is_super_admin = 0 WHERE username = ? AND role = 'admin'", (username,))
    if cursor.rowcount > 0:
        db.commit()
        log_operation(session['user'], '降级管理员', username, '管理员被降级为普通用户')
        flash(f'管理员 {username} 已降级为普通用户')
    else:
        flash('操作失败')
    return redirect(url_for('admin.admins'))

# ---------- 菜品管理 ----------
@admin_bp.route('/dishes')
def dishes():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM dishes ORDER BY id")
    dishes = cursor.fetchall()
    online_count = len([d for d in dishes if d['is_online'] == 1])
    return render_template('admin/dishes.html', dishes=dishes, online_count=online_count)

@admin_bp.route('/dishes/add', methods=['GET', 'POST'])
def dishes_add():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    msg = ''
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        category = request.form.get('category', '').strip()
        price = request.form.get('price', '0').strip()
        daily_limit = request.form.get('daily_limit', '-1').strip()
        if not name or not category or not price or not daily_limit:
            msg = '请填写完整信息'
        else:
            try:
                price_float = float(price)
                if price_float < 0: raise ValueError
                limit = int(daily_limit)
                if limit < -1: raise ValueError
            except:
                msg = '价格必须为正数，每日限量必须为整数（-1表示不限）'
            else:
                image_path = None
                if 'image' in request.files:
                    file = request.files['image']
                    if file and file.filename:
                        allowed_extensions = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
                        filename = secure_filename(file.filename)
                        ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''
                        if ext in allowed_extensions:
                            upload_dir = os.path.join('static', 'uploads', 'dishes')
                            os.makedirs(upload_dir, exist_ok=True)
                            new_filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{secrets.token_hex(4)}.{ext}"
                            file_path = os.path.join(upload_dir, new_filename)
                            file.save(file_path)
                            image_path = f"uploads/dishes/{new_filename}"
                
                db = get_db()
                cursor = db.cursor()
                cursor.execute(
                    "INSERT INTO dishes (name, category, price, is_online, daily_limit, create_time, image) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (name, category, price_float, 1, limit, datetime.now().strftime('%Y-%m-%d %H:%M'), image_path)
                )
                db.commit()
                log_operation(session['user'], '新增菜品', name, f'价格 {price_float}, 限量 {limit}')
                return redirect(url_for('admin.dishes'))
    return render_template('admin/dishes_add.html', msg=msg)

@admin_bp.route('/dishes/toggle')
def dishes_toggle():
    """菜品上下架切换API"""
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401
    try:
        dish_id = int(request.args.get('id', 0))
    except:
        return jsonify({'code': 400, 'msg': '无效的菜品ID'}), 400
    
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT is_online, name FROM dishes WHERE id = ?", (dish_id,))
    dish = cursor.fetchone()
    
    if not dish:
        return jsonify({'code': 404, 'msg': '菜品不存在'}), 404
    
    new_status = 0 if dish['is_online'] == 1 else 1
    cursor.execute("UPDATE dishes SET is_online = ? WHERE id = ?", (new_status, dish_id))
    db.commit()
    log_operation(session['user'], '上下架菜品', dish['name'], f"新状态 {'上架' if new_status == 1 else '下架'}")
    
    return jsonify({
        'code': 200, 
        'msg': f"已{'上架' if new_status == 1 else '下架'}",
        'data': {'is_online': new_status}
    })

@admin_bp.route('/dishes/delete')
def dishes_delete():
    """删除菜品API"""
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401
    try:
        dish_id = int(request.args.get('id', 0))
    except:
        return jsonify({'code': 400, 'msg': '无效的菜品ID'}), 400
    
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT name FROM dishes WHERE id = ?", (dish_id,))
    dish = cursor.fetchone()
    
    if not dish:
        return jsonify({'code': 404, 'msg': '菜品不存在'}), 404
    
    cursor.execute("DELETE FROM dishes WHERE id = ?", (dish_id,))
    db.commit()
    log_operation(session['user'], '删除菜品', dish['name'], None)
    
    return jsonify({'code': 200, 'msg': '删除成功'})

# ==================== 菜品编辑功能 ====================
@admin_bp.route('/dishes/edit/<int:id>', methods=['GET', 'POST'])
def dishes_edit(id):
    """编辑菜品页面 - 支持GET显示表单和POST提交修改"""
    # 权限验证：检查是否为管理员登录状态
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    
    # 获取数据库连接
    db = get_db()
    cursor = db.cursor()
    
    # 查询指定ID的菜品信息
    cursor.execute("SELECT * FROM dishes WHERE id = ?", (id,))
    dish = cursor.fetchone()
    
    # 菜品不存在则重定向回菜品列表
    if not dish:
        return redirect(url_for('admin.dishes'))
    
    msg = ''
    
    # 处理POST请求 - 提交编辑表单
    if request.method == 'POST':
        # 获取表单数据并去除首尾空格
        name = request.form.get('name', '').strip()
        category = request.form.get('category', '').strip()
        price = request.form.get('price', '0').strip()
        daily_limit = request.form.get('daily_limit', '-1').strip()
        
        # 表单验证：检查必填字段
        if not name or not category or not price or not daily_limit:
            msg = '请填写完整信息'
        else:
            # 数据格式验证
            try:
                price_float = float(price)
                if price_float < 0: raise ValueError
                limit = int(daily_limit)
                if limit < -1: raise ValueError
            except:
                msg = '价格必须为正数，每日限量必须为整数（-1表示不限）'
            else:
                # 更新数据库中的菜品信息
                cursor.execute(
                    "UPDATE dishes SET name = ?, category = ?, price = ?, daily_limit = ? WHERE id = ?",
                    (name, category, price_float, limit, id)
                )
                db.commit()
                # 记录操作日志
                log_operation(session['user'], '编辑菜品', name, f'价格 {price_float}, 限量 {limit}')
                return redirect(url_for('admin.dishes'))
    
    # 渲染编辑页面模板
    return render_template('admin/dishes_edit.html', dish=dish, msg=msg)


@admin_bp.route('/api/dishes/edit/<int:id>', methods=['POST'])
def api_dishes_edit(id):
    """菜品编辑API接口 - 用于前端AJAX请求"""
    # 权限验证
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401
    
    # 获取JSON格式的请求数据
    data = request.get_json()
    if not data:
        return jsonify({'code': 400, 'msg': '无效请求数据'}), 400
    
    # 提取并清理表单数据
    name = data.get('name', '').strip()
    category = data.get('category', '').strip()
    price = data.get('price', 0)
    daily_limit = data.get('daily_limit', -1)
    
    # 数据验证：必填字段检查
    if not name or not category:
        return jsonify({'code': 400, 'msg': '菜品名称和分类不能为空'}), 400
    
    # 数据格式验证
    try:
        price_float = float(price)
        if price_float < 0: raise ValueError
        limit = int(daily_limit)
        if limit < -1: raise ValueError
    except:
        return jsonify({'code': 400, 'msg': '价格必须为正数，每日限量必须为整数'}), 400
    
    # 查询菜品是否存在
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT name FROM dishes WHERE id = ?", (id,))
    dish = cursor.fetchone()
    if not dish:
        return jsonify({'code': 404, 'msg': '菜品不存在'}), 404
    
    # 执行更新操作
    cursor.execute(
        "UPDATE dishes SET name = ?, category = ?, price = ?, daily_limit = ? WHERE id = ?",
        (name, category, price_float, limit, id)
    )
    db.commit()
    
    # 记录操作日志
    log_operation(session['user'], '编辑菜品', name, f'价格 {price_float}, 限量 {limit}')
    
    return jsonify({'code': 200, 'msg': '修改成功'})

# ---------- 订单管理 ----------
@admin_bp.route('/orders')
def orders():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM orders ORDER BY create_time DESC")
    orders = cursor.fetchall()
    pending_count = sum(1 for o in orders if o['status'] == 'pending')
    return render_template('admin/orders.html', orders=orders, pending_count=pending_count)

@admin_bp.route('/orders/confirm')
def order_confirm():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    order_no = request.args.get('order_no', '')
    if not order_no:
        return redirect(url_for('admin.orders'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM orders WHERE order_no = ? AND status = 'pending'", (order_no,))
    order = cursor.fetchone()
    if not order:
        return redirect(url_for('admin.orders'))
    username = order['username']
    price = order['price']
    cursor.execute("SELECT balance FROM users WHERE username = ?", (username,))
    user = cursor.fetchone()
    if not user:
        return redirect(url_for('admin.orders'))
    user_balance = user['balance']
    if user_balance < price:
        return render_template('admin/order_confirm_fail.html', username=username, user_balance=user_balance, price=price)
    new_balance = update_user_balance(username, price, 'subtract')
    if new_balance is None:
        return redirect(url_for('admin.orders'))
    cursor.execute(
        "UPDATE orders SET status = 'completed', confirm_time = ? WHERE order_no = ?",
        (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), order_no)
    )
    db.commit()
    log_operation(session['user'], '确认订单', order_no, f'扣费 {price}')

    # WebSocket 实时通知用户 (暂时禁用)
    # notify_order_confirmed(username, {
    #     'order_no': order_no,
    #     'price': price,
    #     'dish_name': order['dish_name']
    # })

    return redirect(url_for('admin.orders'))

@admin_bp.route('/orders/cancel')
def order_cancel():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    order_no = request.args.get('order_no', '')
    if not order_no:
        return redirect(url_for('admin.orders'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "UPDATE orders SET status = 'cancelled', cancel_time = ? WHERE order_no = ? AND status = 'pending'",
        (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), order_no)
    )
    db.commit()
    log_operation(session['user'], '取消订单', order_no, '管理员取消')
    return redirect(url_for('admin.orders'))

# ---------- 系统设置 ----------
@admin_bp.route('/settings', methods=['GET', 'POST'])
def settings():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT key, value FROM settings")
    settings = {row['key']: row['value'] for row in cursor.fetchall()}
    msg = ''
    if request.method == 'POST':
        settings['bookable_start_time'] = request.form.get('start_time', '06:00')
        settings['bookable_end_time'] = request.form.get('end_time', '09:00')
        settings['announcement'] = request.form.get('announcement', '')
        settings['take_address'] = request.form.get('take_address', '')
        settings['take_time_desc'] = request.form.get('take_time_desc', '')
        settings['register_gift_amount'] = request.form.get('register_gift_amount', '10.0')
        settings['password_min_length'] = request.form.get('password_min_length', '8')
        settings['password_require_upper'] = '1' if request.form.get('password_require_upper') else '0'
        settings['password_require_lower'] = '1' if request.form.get('password_require_lower') else '0'
        settings['password_require_digit'] = '1' if request.form.get('password_require_digit') else '0'
        for key, value in settings.items():
            cursor.execute("UPDATE settings SET value = ? WHERE key = ?", (value, key))
        db.commit()
        log_operation(session['user'], '修改设置', None, '系统设置更新')
        msg = '保存成功！'
    return render_template('admin/settings.html', settings=settings, msg=msg)

# ---------- API 接口 ----------
@admin_bp.route('/api/stats')
def api_stats():
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'user'")
    total_user = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM dishes")
    total_food = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM dishes WHERE is_online = 1")
    sale_food = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'pending'")
    pending_order = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM orders")
    total_order = cursor.fetchone()[0]

    cursor.execute("SELECT IFNULL(SUM(price), 0) FROM orders WHERE status = 'completed'")
    total_income = cursor.fetchone()[0]

    return jsonify({
        'code': 200,
        'msg': 'success',
        'totalUser': total_user,
        'totalFood': total_food,
        'saleFood': sale_food,
        'pendingOrder': pending_order,
        'totalOrder': total_order,
        'totalIncome': float(total_income)
    })

@admin_bp.route('/api/order-trend')
def api_order_trend():
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401

    stats = get_order_statistics(7)
    dates = [item['date'] for item in stats]
    counts = [item['count'] for item in stats]

    return jsonify({
        'code': 200,
        'msg': 'success',
        'dates': dates,
        'values': counts
    })

@admin_bp.route('/api/food-sales')
def api_food_sales():
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401

    popular = get_popular_dishes(5)
    names = [item['dish_name'] for item in popular]
    values = [item['cnt'] for item in popular]

    return jsonify({
        'code': 200,
        'msg': 'success',
        'names': names,
        'values': values
    })

@admin_bp.route('/api/orders/list')
def api_order_list():
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401

    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    keyword = request.args.get('keyword', '')
    status = request.args.get('status', '')

    db = get_db()
    cursor = db.cursor()

    conditions = []
    params = []
    if keyword:
        conditions.append("(order_no LIKE ? OR username LIKE ?)")
        params.extend([f'%{keyword}%', f'%{keyword}%'])
    if status:
        conditions.append("status = ?")
        params.append(status)

    where = "WHERE " + " AND ".join(conditions) if conditions else ""

    cursor.execute(f"SELECT COUNT(*) FROM orders {where}", params)
    total = cursor.fetchone()[0]

    offset = (page - 1) * per_page
    cursor.execute(f"""
        SELECT order_no, username, dish_name, price, status, create_time
        FROM orders {where}
        ORDER BY create_time DESC
        LIMIT ? OFFSET ?
    """, params + [per_page, offset])
    rows = cursor.fetchall()

    list_data = []
    for row in rows:
        list_data.append({
            'order_no': row['order_no'],
            'username': row['username'],
            'dish_name': row['dish_name'],
            'price': row['price'],
            'status': row['status'],
            'create_time': row['create_time']
        })

    return jsonify({
        'code': 200,
        'msg': 'success',
        'data': {
            'list': list_data,
            'total': total,
            'pages': (total + per_page - 1) // per_page
        }
    })

@admin_bp.route('/api/orders/update_status')
def api_order_update_status():
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401

    order_no = request.args.get('order_no')
    action = request.args.get('action')

    if not order_no:
        return jsonify({'code': 400, 'msg': '缺少参数'}), 400

    db = get_db()
    cursor = db.cursor()

    if action == 'confirm':
        cursor.execute("SELECT * FROM orders WHERE order_no = ? AND status = 'pending'", (order_no,))
        order = cursor.fetchone()
        if not order:
            return jsonify({'code': 404, 'msg': '订单不存在或状态不正确'}), 404

        username = order['username']
        price = order['price']
        cursor.execute("SELECT balance FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        if not user:
            return jsonify({'code': 500, 'msg': '用户不存在'}), 500

        if user['balance'] < price:
            return jsonify({'code': 400, 'msg': '用户余额不足'}), 400

        new_balance = update_user_balance(username, price, 'subtract')
        if new_balance is None:
            return jsonify({'code': 500, 'msg': '扣费失败'}), 500

        cursor.execute(
            "UPDATE orders SET status = 'completed', confirm_time = ? WHERE order_no = ?",
            (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), order_no)
        )
        db.commit()
        log_operation(session['user'], '确认订单', order_no, f'扣费 {price}')
        return jsonify({'code': 200, 'msg': '确认成功'})

    elif action == 'cancel':
        cursor.execute("SELECT * FROM orders WHERE order_no = ? AND status IN ('pending', 'completed')", (order_no,))
        order = cursor.fetchone()
        if not order:
            return jsonify({'code': 404, 'msg': '订单不存在或状态不正确'}), 404
        
        if order['status'] == 'completed':
            new_balance = update_user_balance(order['username'], order['price'], 'add')
            if new_balance is None:
                return jsonify({'code': 500, 'msg': '退款失败'}), 500
            log_operation(session['user'], '取消订单退款', order_no, f'退款 {order["price"]}')
        
        update_daily_stock(order['dish_id'], order['order_date'], -1)
        cursor.execute(
            "UPDATE orders SET status = 'cancelled', cancel_time = ? WHERE order_no = ?",
            (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), order_no)
        )
        db.commit()
        log_operation(session['user'], '取消订单', order_no, '管理员取消')
        return jsonify({'code': 200, 'msg': '取消成功'})

    else:
        return jsonify({'code': 400, 'msg': '无效操作'}), 400

@admin_bp.route('/api/foods/list')
def api_food_list():
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401

    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    keyword = request.args.get('keyword', '')
    status = request.args.get('status', '')

    db = get_db()
    cursor = db.cursor()

    conditions = []
    params = []
    if keyword:
        conditions.append("(name LIKE ? OR category LIKE ?)")
        params.extend([f'%{keyword}%', f'%{keyword}%'])
    if status == 'on':
        conditions.append("is_online = 1")
    elif status == 'off':
        conditions.append("is_online = 0")

    where = "WHERE " + " AND ".join(conditions) if conditions else ""

    cursor.execute(f"SELECT COUNT(*) FROM dishes {where}", params)
    total = cursor.fetchone()[0]

    offset = (page - 1) * per_page
    cursor.execute(f"""
        SELECT id, name, category, price, is_online, daily_limit
        FROM dishes {where}
        ORDER BY id
        LIMIT ? OFFSET ?
    """, params + [per_page, offset])
    rows = cursor.fetchall()

    list_data = []
    for row in rows:
        list_data.append({
            'id': row['id'],
            'name': row['name'],
            'category': row['category'],
            'price': row['price'],
            'is_online': row['is_online'],
            'daily_limit': row['daily_limit']
        })

    cursor.execute("SELECT COUNT(*) FROM dishes WHERE is_online = 1")
    online_count = cursor.fetchone()[0]

    return jsonify({
        'code': 200,
        'msg': 'success',
        'data': {
            'list': list_data,
            'total': total,
            'pages': (total + per_page - 1) // per_page,
            'online_count': online_count
        }
    })

# ---------- 用户管理 API ----------
@admin_bp.route('/api/users/list')
def api_user_list():
    """返回用户列表（分页、搜索、状态筛选）"""
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401

    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    keyword = request.args.get('keyword', '')
    status = request.args.get('status', '')

    db = get_db()
    cursor = db.cursor()

    conditions = []
    params = []
    if keyword:
        conditions.append("(username LIKE ? OR phone LIKE ?)")
        params.extend([f'%{keyword}%', f'%{keyword}%'])
    if status:
        conditions.append("status = ?")
        params.append(status)

    where = "WHERE " + " AND ".join(conditions) if conditions else ""

    cursor.execute(f"SELECT COUNT(*) FROM users WHERE role = 'user' {where}", params)
    total = cursor.fetchone()[0]

    offset = (page - 1) * per_page
    cursor.execute(f"""
        SELECT username, realname, phone, balance, status, create_time
        FROM users
        WHERE role = 'user' {where}
        ORDER BY create_time DESC
        LIMIT ? OFFSET ?
    """, params + [per_page, offset])
    rows = cursor.fetchall()

    user_list = []
    for row in rows:
        user_list.append({
            'username': row['username'],
            'realname': row['realname'],
            'phone': row['phone'],
            'balance': row['balance'],
            'status': row['status'],
            'create_time': row['create_time']
        })

    return jsonify({
        'code': 200,
        'msg': 'success',
        'data': {
            'list': user_list,
            'total': total,
            'pages': (total + per_page - 1) // per_page
        }
    })

@admin_bp.route('/api/users/recharge', methods=['POST'])
def api_user_recharge():
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401

    data = request.get_json()
    username = data.get('username')
    amount = data.get('amount', 0)

    if not username or amount <= 0:
        return jsonify({'code': 400, 'msg': '参数错误'}), 400

    new_balance = update_user_balance(username, amount, 'add')
    if new_balance is None:
        return jsonify({'code': 404, 'msg': '用户不存在'}), 404

    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "INSERT INTO recharge_records (username, amount, type, operator, time) VALUES (?, ?, ?, ?, ?)",
        (username, amount, 'admin_recharge', session['user'], datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    )
    db.commit()
    log_operation(session['user'], '充值', username, f'金额 {amount}')

    return jsonify({'code': 200, 'msg': '充值成功', 'data': {'new_balance': new_balance}})

@admin_bp.route('/api/users/update-status', methods=['POST'])
def api_user_update_status():
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401

    data = request.get_json()
    username = data.get('username')
    status = data.get('status')

    if not username or status not in ['enabled', 'disabled']:
        return jsonify({'code': 400, 'msg': '参数错误'}), 400

    db = get_db()
    cursor = db.cursor()
    cursor.execute("UPDATE users SET status = ? WHERE username = ?", (status, username))
    db.commit()
    log_operation(session['user'], '修改用户状态', username, f'新状态 {status}')

    return jsonify({'code': 200, 'msg': '操作成功'})

@admin_bp.route('/api/users/reset-pwd', methods=['POST'])
def api_user_reset_pwd():
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401

    if not is_super_admin(session['user']):
        return jsonify({'code': 403, 'msg': '无权限'}), 403

    data = request.get_json()
    username = data.get('username')

    if not username:
        return jsonify({'code': 400, 'msg': '参数错误'}), 400

    alphabet = string.ascii_letters + string.digits
    new_password = ''.join(secrets.choice(alphabet) for _ in range(12))
    while not (any(c.islower() for c in new_password) and any(c.isupper() for c in new_password) and any(c.isdigit() for c in new_password)):
        new_password = ''.join(secrets.choice(alphabet) for _ in range(12))

    db = get_db()
    cursor = db.cursor()
    cursor.execute("UPDATE users SET pwd = ? WHERE username = ?", (pwd_md5(new_password), username))
    db.commit()
    log_operation(session['user'], '重置密码', username, f'密码重置为随机密码')

    return jsonify({'code': 200, 'msg': '重置成功，请立即告知用户修改密码', 'data': {'new_password': new_password}})

# ---------- 操作日志 API ----------
@admin_bp.route('/api/logs/list')
def api_log_list():
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401

    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    operator = request.args.get('operator', '')
    operate_type = request.args.get('operate_type', '')
    start_date = request.args.get('start_date', '')
    end_date = request.args.get('end_date', '')
    target = request.args.get('target', '')

    db = get_db()
    cursor = db.cursor()

    conditions = []
    params = []

    if operator:
        conditions.append("operator LIKE ?")
        params.append(f'%{operator}%')
    if operate_type:
        conditions.append("action = ?")
        params.append(operate_type)
    if target:
        conditions.append("target LIKE ?")
        params.append(f'%{target}%')
    if start_date:
        conditions.append("DATE(time) >= ?")
        params.append(start_date)
    if end_date:
        conditions.append("DATE(time) <= ?")
        params.append(end_date)

    where = "WHERE " + " AND ".join(conditions) if conditions else ""

    cursor.execute(f"SELECT COUNT(*) FROM operation_logs {where}", params)
    total = cursor.fetchone()[0]

    offset = (page - 1) * per_page
    cursor.execute(f"""
        SELECT id, operator, action, target, detail, time
        FROM operation_logs {where}
        ORDER BY time DESC
        LIMIT ? OFFSET ?
    """, params + [per_page, offset])
    rows = cursor.fetchall()

    log_list = []
    for row in rows:
        log_list.append({
            'id': row['id'],
            'operator': row['operator'],
            'operate_type': row['action'],
            'content': row['detail'],
            'target': row['target'] or '-',
            'operate_time': row['time'],
            'ip': '-'
        })

    return jsonify({
        'code': 200,
        'msg': 'success',
        'data': {
            'list': log_list,
            'total': total,
            'pages': (total + per_page - 1) // per_page
        }
    })

@admin_bp.route('/api/logs/export', methods=['POST'])
def api_log_export():
    if 'user' not in session or session.get('role') != 'admin':
        return jsonify({'code': 401, 'msg': '未授权'}), 401

    operator = request.form.get('operator', '')
    operate_type = request.form.get('operate_type', '')
    start_date = request.form.get('start_date', '')
    end_date = request.form.get('end_date', '')
    target = request.form.get('target', '')

    db = get_db()
    cursor = db.cursor()

    conditions = []
    params = []

    if operator:
        conditions.append("operator LIKE ?")
        params.append(f'%{operator}%')
    if operate_type:
        conditions.append("action = ?")
        params.append(operate_type)
    if target:
        conditions.append("target LIKE ?")
        params.append(f'%{target}%')
    if start_date:
        conditions.append("DATE(time) >= ?")
        params.append(start_date)
    if end_date:
        conditions.append("DATE(time) <= ?")
        params.append(end_date)

    where = "WHERE " + " AND ".join(conditions) if conditions else ""

    cursor.execute(f"""
        SELECT id, operator, action, target, detail, time
        FROM operation_logs {where}
        ORDER BY time DESC
    """, params)
    rows = cursor.fetchall()

    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID', '操作人', '操作类型', '目标', '详情', '时间'])
    for row in rows:
        writer.writerow([
            row['id'],
            row['operator'],
            row['action'],
            row['target'] or '',
            row['detail'] or '',
            row['time']
        ])

    output.seek(0)
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv'
    response.headers['Content-Disposition'] = f'attachment; filename=logs_{datetime.now().strftime("%Y%m%d%H%M%S")}.csv'
    log_operation(session['user'], '导出日志', None, '导出操作日志CSV')
    return response

@admin_bp.route('/api/logs/delete', methods=['POST'])
def api_log_delete():
    if 'user' not in session or session.get('role') != 'admin' or not is_super_admin(session['user']):
        return jsonify({'code': 403, 'msg': '无权限'}), 403

    db = get_db()
    cursor = db.cursor()
    cursor.execute("DELETE FROM operation_logs")
    db.commit()
    log_operation(session['user'], '清空日志', None, '清空所有操作日志')
    return jsonify({'code': 200, 'msg': '日志已清空'})

# ---------- 管理员个人中心 ----------
@admin_bp.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    
    username = session.get('user')
    db = get_db()
    cursor = db.cursor()
    msg = ''
    
    if request.method == 'POST':
        realname = request.form.get('realname', '').strip()
        phone = request.form.get('phone', '').strip()
        
        if not realname:
            msg = '真实姓名不能为空'
        elif phone and not phone.isdigit():
            msg = '手机号格式不正确'
        elif phone and len(phone) != 11:
            msg = '手机号必须是11位'
        else:
            cursor.execute(
                "UPDATE users SET realname = ?, phone = ? WHERE username = ?",
                (realname, phone, username)
            )
            db.commit()
            session['realname'] = realname
            log_operation(username, '修改资料', username, f'姓名: {realname}, 手机: {phone}')
            msg = 'success'
    
    cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
    user = cursor.fetchone()
    is_super = is_super_admin(username)
    
    return render_template('admin/profile.html', user=user, msg=msg, is_super=is_super)

@admin_bp.route('/change_password', methods=['GET', 'POST'])
def change_password():
    if 'user' not in session or session.get('role') != 'admin':
        return redirect(url_for('auth.login'))
    
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT value FROM settings WHERE key = 'password_min_length'")
    min_len = int(cursor.fetchone()['value'])
    cursor.execute("SELECT value FROM settings WHERE key = 'password_require_upper'")
    require_upper = cursor.fetchone()['value'] == '1'
    cursor.execute("SELECT value FROM settings WHERE key = 'password_require_lower'")
    require_lower = cursor.fetchone()['value'] == '1'
    cursor.execute("SELECT value FROM settings WHERE key = 'password_require_digit'")
    require_digit = cursor.fetchone()['value'] == '1'
    
    rules = {
        'min_len': min_len,
        'require_upper': require_upper,
        'require_lower': require_lower,
        'require_digit': require_digit
    }
    
    msg = ''
    if request.method == 'POST':
        old = request.form.get('old_pwd', '')
        new = request.form.get('new_pwd', '')
        confirm = request.form.get('confirm_pwd', '')
        
        if not old or not new or not confirm:
            msg = '请填写所有字段'
        elif new != confirm:
            msg = '两次新密码不一致'
        else:
            from utils import validate_password
            valid, err = validate_password(new)
            if not valid:
                msg = err
            else:
                cursor.execute("SELECT pwd FROM users WHERE username = ?", (session['user'],))
                user = cursor.fetchone()
                if user['pwd'] != pwd_md5(old):
                    msg = '原密码错误'
                else:
                    cursor.execute("UPDATE users SET pwd = ? WHERE username = ?", (pwd_md5(new), session['user']))
                    db.commit()
                    log_operation(session['user'], '修改密码', session['user'], '管理员自行修改')
                    msg = 'success'
    
    is_super = is_super_admin(session.get('user'))
    return render_template('admin/change_password.html', rules=rules, msg=msg, is_super=is_super)