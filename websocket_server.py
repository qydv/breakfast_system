from flask_socketio import SocketIO, emit, join_room, leave_room
from flask import session, request
import logging

logger = logging.getLogger(__name__)

# 创建 SocketIO 实例
socketio = SocketIO(cors_allowed_origins="*", async_mode='threading')

# 存储用户连接信息
user_connections = {}  # {username: sid}
admin_connections = {}  # {username: sid}


@socketio.on('connect')
def handle_connect():
    """处理客户端连接"""
    logger.info(f"客户端连接: {request.sid}")
    emit('connected', {'message': '连接成功'})


@socketio.on('disconnect')
def handle_disconnect():
    """处理客户端断开连接"""
    logger.info(f"客户端断开: {request.sid}")
    # 从连接列表中移除
    for username, sid in list(user_connections.items()):
        if sid == request.sid:
            del user_connections[username]
            logger.info(f"用户 {username} 断开连接")
            break
    for username, sid in list(admin_connections.items()):
        if sid == request.sid:
            del admin_connections[username]
            logger.info(f"管理员 {username} 断开连接")
            break


@socketio.on('user_login')
def handle_user_login(data):
    """处理用户登录，加入用户房间"""
    username = data.get('username')
    if username:
        user_connections[username] = request.sid
        join_room(f'user_{username}')
        logger.info(f"用户 {username} 登录，加入房间 user_{username}")
        emit('login_success', {'message': f'欢迎 {username}'})


@socketio.on('admin_login')
def handle_admin_login(data):
    """处理管理员登录，加入管理员房间"""
    username = data.get('username')
    if username:
        admin_connections[username] = request.sid
        join_room('admin_room')  # 所有管理员都在一个房间
        join_room(f'admin_{username}')
        logger.info(f"管理员 {username} 登录，加入房间 admin_room")
        emit('login_success', {'message': f'欢迎管理员 {username}'})


def notify_user(username, notification_type, title, message, data=None):
    """
    向指定用户发送通知
    :param username: 用户名
    :param notification_type: 通知类型 (order, payment, system)
    :param title: 通知标题
    :param message: 通知内容
    :param data: 附加数据
    """
    try:
        room = f'user_{username}'
        socketio.emit('notification', {
            'type': notification_type,
            'title': title,
            'message': message,
            'data': data or {},
            'timestamp': __import__('time').time()
        }, room=room)
        logger.info(f"向用户 {username} 发送通知: {title}")
        return True
    except Exception as e:
        logger.error(f"发送通知失败: {e}")
        return False


def notify_all_admins(notification_type, title, message, data=None):
    """
    向所有在线管理员发送通知
    :param notification_type: 通知类型 (order, payment, system)
    :param title: 通知标题
    :param message: 通知内容
    :param data: 附加数据
    """
    try:
        socketio.emit('notification', {
            'type': notification_type,
            'title': title,
            'message': message,
            'data': data or {},
            'timestamp': __import__('time').time()
        }, room='admin_room')
        logger.info(f"向所有管理员发送通知: {title}")
        return True
    except Exception as e:
        logger.error(f"发送管理员通知失败: {e}")
        return False


def notify_new_order(order_data):
    """通知管理员有新订单"""
    return notify_all_admins(
        'order',
        '新订单提醒',
        f"收到新订单 #{order_data.get('order_no', 'Unknown')}",
        order_data
    )


def notify_order_confirmed(username, order_data):
    """通知用户订单已确认"""
    return notify_user(
        username,
        'order',
        '订单已确认',
        f"您的订单 #{order_data.get('order_no', 'Unknown')} 已被商家确认",
        order_data
    )


def notify_order_ready(username, order_data):
    """通知用户订单已准备好"""
    return notify_user(
        username,
        'order',
        '订单已准备好',
        f"您的订单 #{order_data.get('order_no', 'Unknown')} 已准备好，可以取餐了",
        order_data
    )


def notify_payment_success(username, payment_data):
    """通知用户支付成功"""
    return notify_user(
        username,
        'payment',
        '支付成功',
        f"充值 {payment_data.get('amount', 0)} 元成功",
        payment_data
    )


def notify_payment_received(admin_data):
    """通知管理员收到支付"""
    return notify_all_admins(
        'payment',
        '收到充值',
        f"用户 {admin_data.get('username', 'Unknown')} 充值 {admin_data.get('amount', 0)} 元",
        admin_data
    )


def notify_system_message(username, title, message):
    """发送系统消息"""
    return notify_user(
        username,
        'system',
        title,
        message
    )
