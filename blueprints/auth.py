from flask import Blueprint, render_template, request, redirect, session, url_for
from flask import jsonify  
from models import get_db
from utils import pwd_md5, validate_password, log_operation
from datetime import datetime

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        if not username or not password:
            return render_template('auth/login.html', err='请输入用户名和密码')
        db = get_db()
        cursor = db.cursor()
        cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        if not user:
            return render_template('auth/login.html', err='用户名不存在')
        if user['pwd'] != pwd_md5(password):
            return render_template('auth/login.html', err='密码错误')
        if user['status'] != 'enabled':
            return render_template('auth/login.html', err='账号已禁用')
        session['user'] = username
        session['role'] = user['role']
        session['realname'] = user['realname']
        log_operation(username, '登录', username, '用户登录成功')
        if user['role'] == 'admin':
            return redirect('/admin')
        else:
            return redirect('/user/home')
    return render_template('auth/login.html')

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT value FROM settings WHERE key = 'register_gift_amount'")
    gift_amount = float(cursor.fetchone()['value'])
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

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        confirm_pwd = request.form.get('confirm_pwd', '').strip()
        realname = request.form.get('realname', '').strip()
        phone = request.form.get('phone', '').strip()
        if not all([username, password, confirm_pwd, realname, phone]):
            return render_template('auth/register.html', msg='请填写所有必填字段', gift_amount=gift_amount, rules=rules)
        if password != confirm_pwd:
            return render_template('auth/register.html', msg='两次输入的密码不一致', gift_amount=gift_amount, rules=rules)
        valid, err_msg = validate_password(password)
        if not valid:
            return render_template('auth/register.html', msg=err_msg, gift_amount=gift_amount, rules=rules)
        cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
        if cursor.fetchone():
            return render_template('auth/register.html', msg='用户名已存在', gift_amount=gift_amount, rules=rules)
        cursor.execute(
            "INSERT INTO users (username, pwd, role, status, realname, phone, balance, is_super_admin) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (username, pwd_md5(password), 'user', 'enabled', realname, phone, gift_amount, 0)
        )
        cursor.execute(
            "INSERT INTO recharge_records (username, amount, type, operator, time) VALUES (?, ?, ?, ?, ?)",
            (username, gift_amount, 'register_gift', 'system', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        )
        db.commit()
        log_operation('system', '注册', username, f'赠送金额 {gift_amount}')
        return redirect(url_for('auth.login', registered='1'))
    return render_template('auth/register.html', gift_amount=gift_amount, rules=rules)

@auth_bp.route('/logout')
def logout():
    log_operation(session.get('user', 'unknown'), '退出', session.get('user'), '用户退出')
    session.clear()
    return redirect(url_for('auth.login'))

@auth_bp.route('/forgot_password')
def forgot_password():
    return render_template('auth/forgot_password.html')


@auth_bp.route('/api/login', methods=['POST'])
def api_login():
    """JSON API 登录接口（供前端 AJAX 调用）"""
    data = request.get_json()
    if not data:
        return jsonify({'code': 400, 'msg': '请求格式错误'}), 400

    username = data.get('username', '').strip()
    password = data.get('password', '').strip()
    if not username or not password:
        return jsonify({'code': 400, 'msg': '请输入用户名和密码'}), 400

    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
    user = cursor.fetchone()
    if not user:
        return jsonify({'code': 401, 'msg': '用户名不存在'}), 401
    if user['pwd'] != pwd_md5(password):
        return jsonify({'code': 401, 'msg': '密码错误'}), 401
    if user['status'] != 'enabled':
        return jsonify({'code': 403, 'msg': '账号已禁用'}), 403

    # 写入 session
    session['user'] = username
    session['role'] = user['role']
    session['realname'] = user['realname']
    log_operation(username, '登录', username, '用户登录成功')

    return jsonify({
        'code': 200,
        'msg': '登录成功',
        'data': {
            'user': {
                'username': username,
                'role': user['role'],
                'realname': user['realname']
            }
        }
    })