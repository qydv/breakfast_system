from flask import Blueprint, render_template, request, redirect, session, jsonify, make_response, url_for
from models import get_db
from utils import (
    get_user_balance, is_bookable_time, check_dish_available, update_daily_stock,
    log_operation, validate_password, pwd_md5, update_user_balance, try_reserve_stock,
    create_notification, add_balance_record, get_unread_notification_count
)
# from websocket_server import notify_new_order, notify_user  # 暂时禁用 WebSocket
from datetime import datetime, date, timedelta
import uuid

# 定义蓝图
user_bp = Blueprint('user', __name__, url_prefix='/user')

@user_bp.route('/home')
def home():
    if 'user' not in session or session.get('role') != 'user':
        return redirect(url_for('auth.login'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT value FROM settings WHERE key = 'announcement'")
    announcement = cursor.fetchone()['value']
    cursor.execute("SELECT value FROM settings WHERE key = 'bookable_start_time'")
    start_time = cursor.fetchone()['value']
    cursor.execute("SELECT value FROM settings WHERE key = 'bookable_end_time'")
    end_time = cursor.fetchone()['value']
    cursor.execute("SELECT value FROM settings WHERE key = 'take_address'")
    take_address = cursor.fetchone()['value']
    cursor.execute("SELECT value FROM settings WHERE key = 'take_time_desc'")
    take_time_desc = cursor.fetchone()['value']
    bookable = is_bookable_time()
    balance = get_user_balance(session.get('user'))
    bookable_text = '当前可预订' if bookable else '当前不可预订'
    bookable_class = 'status-enabled' if bookable else 'status-disabled'
    btn_text = '立即预订早餐' if bookable else '查看预订时间'
    
    # 获取今日菜品列表
    today = date.today().isoformat()
    cursor.execute("""
        SELECT d.id, d.name, d.price, d.daily_limit, d.image,
               COALESCE(ds.sold_count, 0) as sold_count
        FROM dishes d
        LEFT JOIN daily_stock ds ON d.id = ds.dish_id AND ds.order_date = ?
        WHERE d.is_online = 1
        ORDER BY d.id DESC
    """, (today,))
    dishes = cursor.fetchall()
    
    # 获取未读通知数量
    unread_count = get_unread_notification_count(session.get('user'))
    
    return render_template('user/home.html',
                           announcement=announcement,
                           start_time=start_time,
                           end_time=end_time,
                           take_address=take_address,
                           take_time_desc=take_time_desc,
                           bookable=bookable,
                           bookable_text=bookable_text,
                           bookable_class=bookable_class,
                           btn_text=btn_text,
                           balance=balance,
                           dishes=dishes,
                           unread_count=unread_count)

@user_bp.route('/api/balance')
def api_balance():
    if 'user' not in session or session.get('role') != 'user':
        return jsonify({'error': 'unauthorized'}), 401
    balance = get_user_balance(session.get('user'))
    response = make_response(jsonify({'balance': balance}))
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

@user_bp.route('/recharge', methods=['GET', 'POST'])
def recharge():
    """用户充值功能"""
    if 'user' not in session or session.get('role') != 'user':
        return redirect(url_for('auth.login'))
    
    db = get_db()
    cursor = db.cursor()
    balance = get_user_balance(session.get('user'))
    msg = ''
    msg_type = ''
    
    # 预设充值金额选项
    amount_options = [10, 20, 50, 100, 200]
    
    if request.method == 'POST':
        try:
            amount = float(request.form.get('amount', 0))
            payment_method = request.form.get('payment_method', 'alipay')
        except (ValueError, TypeError):
            msg = '请输入有效的充值金额'
            msg_type = 'error'
        else:
            if amount <= 0:
                msg = '充值金额必须大于0'
                msg_type = 'error'
            elif amount > 10000:
                msg = '单次充值金额不能超过10000元'
                msg_type = 'error'
            else:
                # 模拟支付成功（实际项目中需要对接真实支付接口）
                # 这里直接增加余额
                new_balance = update_user_balance(session.get('user'), amount, 'add')
                
                if new_balance is not None:
                    # 添加余额变动记录
                    add_balance_record(
                        session.get('user'), 
                        amount, 
                        new_balance, 
                        '充值', 
                        f'充值方式: {payment_method}'
                    )
                    # 发送充值成功通知
                    create_notification(
                        session.get('user'), 
                        '充值成功', 
                        f'成功充值 {amount:.2f} 元，当前余额 {new_balance:.2f} 元', 
                        'payment'
                    )
                    db.commit()
                    log_operation(session['user'], '充值', session['user'], f'金额 {amount} 元, 方式 {payment_method}')
                    msg = f'充值成功！充值金额：{amount:.2f} 元'
                    msg_type = 'success'
                    balance = new_balance
                else:
                    msg = '充值失败，请稍后重试'
                    msg_type = 'error'
    
    return render_template('user/recharge.html', 
                           balance=balance, 
                           amount_options=amount_options,
                           msg=msg, 
                           msg_type=msg_type)

@user_bp.route('/wallet')
def wallet():
    """用户钱包页面"""
    if 'user' not in session or session.get('role') != 'user':
        return redirect(url_for('auth.login'))
    
    username = session.get('user')
    balance = get_user_balance(username)
    db = get_db()
    cursor = db.cursor()
    
    # 获取最近的余额变动记录
    cursor.execute("""
        SELECT * FROM balance_records 
        WHERE username = ? 
        ORDER BY create_time DESC 
        LIMIT 10
    """, (username,))
    recent_records = cursor.fetchall()
    
    # 获取本月消费统计
    current_month = date.today().strftime('%Y-%m')
    cursor.execute("""
        SELECT 
            SUM(CASE WHEN type = '消费' THEN ABS(amount) ELSE 0 END) as total_spent,
            SUM(CASE WHEN type = '充值' THEN amount ELSE 0 END) as total_recharged,
            COUNT(CASE WHEN type = '消费' THEN 1 END) as order_count
        FROM balance_records 
        WHERE username = ? AND create_time LIKE ?
    """, (username, f'{current_month}%'))
    stats = cursor.fetchone()
    
    return render_template('user/wallet.html',
                           balance=balance,
                           recent_records=recent_records,
                           stats=stats)

@user_bp.route('/change_password', methods=['GET', 'POST'])
def change_password():
    if 'user' not in session or session.get('role') != 'user':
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
                    log_operation(session['user'], '修改密码', session['user'], '用户自行修改')
                    msg = '密码修改成功！'
    return render_template('user/change_password.html', rules=rules, msg=msg)

@user_bp.route('/cancel_order')
def cancel_order():
    if 'user' not in session or session.get('role') != 'user':
        return redirect(url_for('auth.login'))
    order_no = request.args.get('order_no', '')
    if not order_no:
        return redirect(url_for('user.orders'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM orders WHERE order_no = ? AND username = ? AND status = 'pending'", (order_no, session['user']))
    order = cursor.fetchone()
    if order:
        cursor.execute("UPDATE orders SET status = 'cancelled', cancel_time = ? WHERE order_no = ?", (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), order_no))
        update_daily_stock(order['dish_id'], order['order_date'], -1)
        db.commit()
        log_operation(session['user'], '取消订单', order_no, '用户自行取消')
    return redirect(url_for('user.orders'))

@user_bp.route('/book', methods=['GET', 'POST'])
def book():
    if 'user' not in session or session.get('role') != 'user':
        return redirect(url_for('auth.login'))
    if not is_bookable_time():
        db = get_db()
        cursor = db.cursor()
        cursor.execute("SELECT value FROM settings WHERE key = 'bookable_start_time'")
        start_time_str = cursor.fetchone()['value']
        cursor.execute("SELECT value FROM settings WHERE key = 'bookable_end_time'")
        end_time_str = cursor.fetchone()['value']
        now = datetime.now()

        # 计算距离下次可预订的剩余时间
        current_time = now.time()
        start_time_obj = datetime.strptime(start_time_str, "%H:%M").time()

        if current_time < start_time_obj:
            next_start = datetime.combine(now.date(), start_time_obj)
        else:
            next_start = datetime.combine(now.date() + timedelta(days=1), start_time_obj)

        delta = next_start - now
        total_seconds = int(delta.total_seconds())
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60

        return render_template('user/not_bookable.html',
                               start_time=start_time_str,
                               end_time=end_time_str,
                               now=now,
                               hours=hours,
                               minutes=minutes)

    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM dishes WHERE is_online = 1")
    dishes = cursor.fetchall()
    msg = ''
    balance = get_user_balance(session.get('user'))

    if request.method == 'POST':
        try:
            dish_id = int(request.form.get('dish_id', 0))
            quantity = int(request.form.get('quantity', 1))
            if quantity < 1:
                quantity = 1
        except:
            msg = '请选择有效的菜品'
        else:
            selected_dish = None
            for d in dishes:
                if d['id'] == dish_id:
                    selected_dish = d
                    break
            if not selected_dish:
                msg = '所选菜品不存在或已下架'
            else:
                total_price = selected_dish['price'] * quantity
                today = date.today().isoformat()
                cursor.execute('''
                    SELECT COUNT(*) as cnt FROM orders
                    WHERE username = ? AND dish_id = ? AND order_date = ? AND status != 'cancelled'
                ''', (session['user'], dish_id, today))
                existing_count = cursor.fetchone()['cnt']
                if existing_count > 0:
                    msg = '您今日已预订过该菜品，不能重复预订'
                else:
                    if balance < total_price:
                        return render_template('user/balance_insufficient.html', balance=balance, price=total_price)
                    
                    all_reserved = True
                    for _ in range(quantity):
                        reserved, err = try_reserve_stock(dish_id, today)
                        if not reserved:
                            all_reserved = False
                            msg = err if err else '库存不足'
                            break
                    
                    if all_reserved:
                        new_balance = update_user_balance(session['user'], total_price, 'subtract')
                        if new_balance is None:
                            for _ in range(quantity):
                                update_daily_stock(dish_id, today, -1)
                            msg = '扣款失败，请稍后重试'
                        else:
                            order_no = str(uuid.uuid4()).replace('-', '')[:16]
                            cursor.execute(
                                "INSERT INTO orders (order_no, username, dish_id, dish_name, price, status, create_time, order_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                (order_no, session.get('user'), dish_id, selected_dish['name'], total_price, 'completed', datetime.now().strftime('%Y-%m-%d %H:%M:%S'), today)
                            )
                            # 添加余额变动记录
                            add_balance_record(
                                session.get('user'), 
                                -total_price, 
                                new_balance, 
                                '消费', 
                                f'预订 {selected_dish["name"]} x{quantity}', 
                                order_no
                            )
                            # 发送订单成功通知
                            create_notification(
                                session.get('user'),
                                '预订成功',
                                f'您已成功预订 {selected_dish["name"]} x{quantity}，订单号：{order_no}，消费 {total_price} 元',
                                'order'
                            )
                            db.commit()
                            log_operation(session['user'], '预订', order_no, f'菜品 {selected_dish["name"]} x{quantity}, 扣款 {total_price}')

                            # WebSocket 实时通知商家 (暂时禁用)
                            # notify_new_order({
                            #     'order_no': order_no,
                            #     'username': session.get('user'),
                            #     'dish_name': selected_dish['name'],
                            #     'quantity': quantity,
                            #     'price': total_price,
                            #     'order_date': today
                            # })

                            now = datetime.now()
                            return render_template('user/book_success.html', order_no=order_no, dish_name=selected_dish['name'], price=total_price, now=now, balance=new_balance, quantity=quantity)

    # 为每个菜品计算剩余份数
    today = date.today().isoformat()
    dish_list = []
    for dish in dishes:
        cursor.execute("SELECT sold_count FROM daily_stock WHERE dish_id = ? AND order_date = ?", (dish['id'], today))
        stock = cursor.fetchone()
        sold = stock['sold_count'] if stock else 0
        if dish['daily_limit'] != -1:
            remain = dish['daily_limit'] - sold
            stock_info = f'剩余 {remain} 份'
            disabled = remain <= 0
        else:
            stock_info = '不限量'
            disabled = False
        dish_list.append({
            'id': dish['id'],
            'name': dish['name'],
            'category': dish['category'],
            'price': dish['price'],
            'stock_info': stock_info,
            'disabled': disabled,
            'remain': remain if dish['daily_limit'] != -1 else None,
            'daily_limit': dish['daily_limit'],
            'image': dish['image'] if 'image' in dish.keys() else None
        })
    return render_template('user/book.html', dishes=dish_list, balance=balance, msg=msg)

@user_bp.route('/orders')
def orders():
    if 'user' not in session or session.get('role') != 'user':
        return redirect(url_for('auth.login'))
    page = request.args.get('page', 1, type=int)
    per_page = 10
    offset = (page - 1) * per_page
    username = session.get('user')
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT COUNT(*) as count FROM orders WHERE username = ?", (username,))
    total = cursor.fetchone()['count']
    cursor.execute("SELECT * FROM orders WHERE username = ? ORDER BY create_time DESC LIMIT ? OFFSET ?", (username, per_page, offset))
    orders = cursor.fetchall()
    total_amount = sum(o['price'] for o in orders if o['status'] == 'completed')
    total_pages = (total + per_page - 1) // per_page
    return render_template('user/orders.html', orders=orders, total_amount=total_amount, page=page, total_pages=total_pages, total=total)

@user_bp.route('/balance_records')
def balance_records():
    if 'user' not in session or session.get('role') != 'user':
        return redirect(url_for('auth.login'))
    page = request.args.get('page', 1, type=int)
    per_page = 15
    offset = (page - 1) * per_page
    username = session.get('user')
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT COUNT(*) as count FROM balance_records WHERE username = ?", (username,))
    total = cursor.fetchone()['count']
    cursor.execute("""
        SELECT * FROM balance_records 
        WHERE username = ? 
        ORDER BY create_time DESC 
        LIMIT ? OFFSET ?
    """, (username, per_page, offset))
    records = cursor.fetchall()
    total_pages = (total + per_page - 1) // per_page
    balance = get_user_balance(username)
    return render_template('user/balance_records.html', 
                           records=records, 
                           balance=balance,
                           page=page, 
                           total_pages=total_pages, 
                           total=total)

@user_bp.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user' not in session or session.get('role') != 'user':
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
    return render_template('user/profile.html', user=user, msg=msg)

@user_bp.route('/favorites')
def favorites():
    if 'user' not in session or session.get('role') != 'user':
        return redirect(url_for('auth.login'))
    username = session.get('user')
    db = get_db()
    cursor = db.cursor()
    cursor.execute("""
        SELECT d.*, f.create_time as favorite_time
        FROM user_favorites f
        JOIN dishes d ON f.dish_id = d.id
        WHERE f.username = ?
        ORDER BY f.create_time DESC
    """, (username,))
    favorites = cursor.fetchall()
    return render_template('user/favorites.html', favorites=favorites)

@user_bp.route('/api/favorite/<int:dish_id>', methods=['POST', 'DELETE'])
def api_favorite(dish_id):
    if 'user' not in session or session.get('role') != 'user':
        return jsonify({'code': 401, 'msg': '请先登录'})
    username = session.get('user')
    db = get_db()
    cursor = db.cursor()
    
    if request.method == 'POST':
        cursor.execute("SELECT id FROM user_favorites WHERE username = ? AND dish_id = ?", (username, dish_id))
        if cursor.fetchone():
            return jsonify({'code': 400, 'msg': '已收藏'})
        cursor.execute(
            "INSERT INTO user_favorites (username, dish_id, create_time) VALUES (?, ?, ?)",
            (username, dish_id, datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        )
        db.commit()
        return jsonify({'code': 200, 'msg': '收藏成功'})
    else:
        cursor.execute("DELETE FROM user_favorites WHERE username = ? AND dish_id = ?", (username, dish_id))
        db.commit()
        return jsonify({'code': 200, 'msg': '取消收藏成功'})

@user_bp.route('/notifications')
def notifications():
    if 'user' not in session or session.get('role') != 'user':
        return redirect(url_for('auth.login'))
    username = session.get('user')
    db = get_db()
    cursor = db.cursor()
    cursor.execute("""
        SELECT * FROM notifications 
        WHERE username = ? 
        ORDER BY create_time DESC
    """, (username,))
    notifications = cursor.fetchall()
    cursor.execute("UPDATE notifications SET is_read = 1 WHERE username = ?", (username,))
    db.commit()
    return render_template('user/notifications.html', notifications=notifications)

@user_bp.route('/api/notifications/unread')
def api_unread_count():
    if 'user' not in session or session.get('role') != 'user':
        return jsonify({'code': 401, 'count': 0})
    username = session.get('user')
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT COUNT(*) as count FROM notifications WHERE username = ? AND is_read = 0", (username,))
    count = cursor.fetchone()['count']
    return jsonify({'code': 200, 'count': count})

@user_bp.route('/rate/<order_no>', methods=['GET', 'POST'])
def rate_order(order_no):
    if 'user' not in session or session.get('role') != 'user':
        return redirect(url_for('auth.login'))
    username = session.get('user')
    db = get_db()
    cursor = db.cursor()
    
    cursor.execute("SELECT * FROM orders WHERE order_no = ? AND username = ?", (order_no, username))
    order = cursor.fetchone()
    if not order:
        return redirect(url_for('user.orders'))
    
    if order['status'] != 'completed':
        return redirect(url_for('user.orders'))
    
    cursor.execute("SELECT * FROM dish_ratings WHERE order_no = ?", (order_no,))
    if cursor.fetchone():
        return redirect(url_for('user.orders'))
    
    msg = ''
    if request.method == 'POST':
        rating = int(request.form.get('rating', 5))
        comment = request.form.get('comment', '').strip()
        
        if rating < 1 or rating > 5:
            msg = '评分必须在1-5之间'
        else:
            cursor.execute(
                "INSERT INTO dish_ratings (username, dish_id, order_no, rating, comment, create_time) VALUES (?, ?, ?, ?, ?, ?)",
                (username, order['dish_id'], order_no, rating, comment, datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
            )
            db.commit()
            return redirect(url_for('user.orders'))
    
    return render_template('user/rate.html', order=order, msg=msg)