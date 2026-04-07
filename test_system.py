# -*- coding: utf-8 -*-
"""
早餐预订系统 - 自动化测试脚本
功能：测试系统所有核心功能和稳定性
"""

import requests
import json
import time
import sys
from datetime import datetime, date

BASE_URL = "http://127.0.0.1:5000"

class TestResult:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.errors = []
        self.start_time = time.time()
    
    def add_pass(self, test_name):
        self.passed += 1
        print(f"  ✅ {test_name}")
    
    def add_fail(self, test_name, error):
        self.failed += 1
        self.errors.append(f"{test_name}: {error}")
        print(f"  ❌ {test_name} - {error}")
    
    def summary(self):
        duration = time.time() - self.start_time
        total = self.passed + self.failed
        print("\n" + "="*60)
        print("📊 测试结果汇总")
        print("="*60)
        print(f"  总测试数: {total}")
        print(f"  通过: {self.passed} ✅")
        print(f"  失败: {self.failed} ❌")
        print(f"  通过率: {(self.passed/total*100):.1f}%" if total > 0 else "  通过率: 0%")
        print(f"  耗时: {duration:.2f}秒")
        
        if self.errors:
            print("\n❌ 失败详情:")
            for err in self.errors:
                print(f"  - {err}")
        
        print("="*60)
        return self.failed == 0

result = TestResult()
session = requests.Session()

def print_section(title):
    print(f"\n{'='*60}")
    print(f"🔍 {title}")
    print("="*60)

# ==================== 1. 系统基础测试 ====================
print_section("1. 系统基础测试")

try:
    response = session.get(f"{BASE_URL}/", allow_redirects=True)
    if response.status_code in [200, 302]:
        result.add_pass("系统首页访问")
    else:
        result.add_fail("系统首页访问", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("系统首页访问", str(e))

try:
    response = session.get(f"{BASE_URL}/auth/login")
    if response.status_code == 200:
        result.add_pass("登录页面访问")
    else:
        result.add_fail("登录页面访问", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("登录页面访问", str(e))

try:
    response = session.get(f"{BASE_URL}/auth/register")
    if response.status_code == 200:
        result.add_pass("注册页面访问")
    else:
        result.add_fail("注册页面访问", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("注册页面访问", str(e))

# ==================== 2. 用户认证测试 ====================
print_section("2. 用户认证测试")

try:
    response = session.post(f"{BASE_URL}/auth/login", data={
        "username": "admin",
        "password": "123456"
    }, allow_redirects=False)
    if response.status_code in [200, 302]:
        result.add_pass("管理员登录")
    else:
        result.add_fail("管理员登录", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("管理员登录", str(e))

try:
    response = session.post(f"{BASE_URL}/auth/api/login", json={
        "username": "admin",
        "password": "123456"
    })
    if response.status_code == 200:
        data = response.json()
        if data.get("code") == 200:
            result.add_pass("管理员API登录")
        else:
            result.add_fail("管理员API登录", data.get("msg", "未知错误"))
    else:
        result.add_fail("管理员API登录", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("管理员API登录", str(e))

try:
    test_session = requests.Session()
    response = test_session.post(f"{BASE_URL}/auth/login", data={
        "username": "yy",
        "password": "123123"
    }, allow_redirects=False)
    if response.status_code in [200, 302]:
        result.add_pass("普通用户登录")
    else:
        result.add_fail("普通用户登录", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("普通用户登录", str(e))

try:
    response = session.post(f"{BASE_URL}/auth/login", data={
        "username": "wronguser",
        "password": "wrongpass"
    })
    if "用户名不存在" in response.text or "密码错误" in response.text:
        result.add_pass("错误密码验证")
    else:
        result.add_fail("错误密码验证", "未正确拒绝错误密码")
except Exception as e:
    result.add_fail("错误密码验证", str(e))

# ==================== 3. 管理员功能测试 ====================
print_section("3. 管理员功能测试")

try:
    response = session.get(f"{BASE_URL}/admin")
    if response.status_code == 200:
        result.add_pass("管理员首页访问")
    else:
        result.add_fail("管理员首页访问", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("管理员首页访问", str(e))

try:
    response = session.get(f"{BASE_URL}/admin/users")
    if response.status_code == 200:
        result.add_pass("用户管理页面")
    else:
        result.add_fail("用户管理页面", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("用户管理页面", str(e))

try:
    response = session.get(f"{BASE_URL}/admin/dishes")
    if response.status_code == 200:
        result.add_pass("菜品管理页面")
    else:
        result.add_fail("菜品管理页面", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("菜品管理页面", str(e))

try:
    response = session.get(f"{BASE_URL}/admin/orders")
    if response.status_code == 200:
        result.add_pass("订单管理页面")
    else:
        result.add_fail("订单管理页面", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("订单管理页面", str(e))

try:
    response = session.get(f"{BASE_URL}/admin/recharge")
    if response.status_code == 200:
        result.add_pass("充值管理页面")
    else:
        result.add_fail("充值管理页面", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("充值管理页面", str(e))

try:
    response = session.get(f"{BASE_URL}/admin/logs")
    if response.status_code == 200:
        result.add_pass("操作日志页面")
    else:
        result.add_fail("操作日志页面", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("操作日志页面", str(e))

try:
    response = session.get(f"{BASE_URL}/admin/settings")
    if response.status_code == 200:
        result.add_pass("系统设置页面")
    else:
        result.add_fail("系统设置页面", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("系统设置页面", str(e))

# ==================== 4. API接口测试 ====================
print_section("4. API接口测试")

try:
    response = session.get(f"{BASE_URL}/admin/api/users/list")
    if response.status_code == 200:
        data = response.json()
        if data.get("code") == 200:
            result.add_pass("用户列表API")
        else:
            result.add_fail("用户列表API", data.get("msg", "未知错误"))
    else:
        result.add_fail("用户列表API", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("用户列表API", str(e))

try:
    response = session.get(f"{BASE_URL}/admin/api/foods/list")
    if response.status_code == 200:
        data = response.json()
        if data.get("code") == 200:
            result.add_pass("菜品列表API")
        else:
            result.add_fail("菜品列表API", data.get("msg", "未知错误"))
    else:
        result.add_fail("菜品列表API", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("菜品列表API", str(e))

try:
    response = session.get(f"{BASE_URL}/admin/api/orders/list?page=1&per_page=10")
    if response.status_code == 200:
        data = response.json()
        if data.get("code") == 200:
            result.add_pass("订单列表API")
        else:
            result.add_fail("订单列表API", data.get("msg", "未知错误"))
    else:
        result.add_fail("订单列表API", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("订单列表API", str(e))

try:
    response = session.get(f"{BASE_URL}/admin/api/stats")
    if response.status_code == 200:
        data = response.json()
        if data.get("code") == 200:
            result.add_pass("仪表盘统计API")
        else:
            result.add_fail("仪表盘统计API", data.get("msg", "未知错误"))
    else:
        result.add_fail("仪表盘统计API", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("仪表盘统计API", str(e))

# ==================== 5. 用户端功能测试 ====================
print_section("5. 用户端功能测试")

user_session = requests.Session()
try:
    response = user_session.post(f"{BASE_URL}/auth/login", data={
        "username": "yy",
        "password": "123123"
    }, allow_redirects=False)
    if response.status_code in [200, 302]:
        result.add_pass("用户登录准备")
    else:
        result.add_fail("用户登录准备", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("用户登录准备", str(e))

try:
    response = user_session.get(f"{BASE_URL}/user/home")
    if response.status_code == 200:
        result.add_pass("用户首页访问")
    else:
        result.add_fail("用户首页访问", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("用户首页访问", str(e))

try:
    response = user_session.get(f"{BASE_URL}/user/book")
    if response.status_code == 200:
        result.add_pass("预订页面访问")
    else:
        result.add_fail("预订页面访问", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("预订页面访问", str(e))

try:
    response = user_session.get(f"{BASE_URL}/user/orders")
    if response.status_code == 200:
        result.add_pass("用户订单页面")
    else:
        result.add_fail("用户订单页面", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("用户订单页面", str(e))

try:
    response = user_session.get(f"{BASE_URL}/user/change_password")
    if response.status_code == 200:
        result.add_pass("修改密码页面")
    else:
        result.add_fail("修改密码页面", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("修改密码页面", str(e))

# ==================== 6. 数据库操作测试 ====================
print_section("6. 数据库操作测试")

try:
    response = session.get(f"{BASE_URL}/admin/api/users/list")
    data = response.json()
    if data.get("code") == 200 and "data" in data:
        users = data["data"].get("list", [])
        if len(users) > 0:
            result.add_pass(f"用户数据读取 ({len(users)}条)")
        else:
            result.add_pass("用户数据读取 (空)")
    else:
        result.add_fail("用户数据读取", "数据格式错误")
except Exception as e:
    result.add_fail("用户数据读取", str(e))

try:
    response = session.get(f"{BASE_URL}/admin/api/foods/list")
    data = response.json()
    if data.get("code") == 200 and "data" in data:
        dishes = data["data"].get("list", [])
        if len(dishes) > 0:
            result.add_pass(f"菜品数据读取 ({len(dishes)}条)")
        else:
            result.add_pass("菜品数据读取 (空)")
    else:
        result.add_fail("菜品数据读取", "数据格式错误")
except Exception as e:
    result.add_fail("菜品数据读取", str(e))

try:
    response = session.get(f"{BASE_URL}/admin/api/orders/list?page=1&per_page=10")
    data = response.json()
    if data.get("code") == 200 and "data" in data:
        orders = data["data"].get("list", [])
        if len(orders) > 0:
            result.add_pass(f"订单数据读取 ({len(orders)}条)")
        else:
            result.add_pass("订单数据读取 (空)")
    else:
        result.add_fail("订单数据读取", "数据格式错误")
except Exception as e:
    result.add_fail("订单数据读取", str(e))

# ==================== 7. 安全性测试 ====================
print_section("7. 安全性测试")

try:
    no_auth_session = requests.Session()
    response = no_auth_session.get(f"{BASE_URL}/admin")
    if response.status_code in [302, 401] or "登录" in response.text:
        result.add_pass("未授权访问拦截")
    else:
        result.add_fail("未授权访问拦截", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("未授权访问拦截", str(e))

try:
    response = no_auth_session.get(f"{BASE_URL}/admin/api/users/list")
    if response.status_code in [302, 401]:
        result.add_pass("API未授权拦截")
    else:
        result.add_fail("API未授权拦截", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("API未授权拦截", str(e))

try:
    response = session.post(f"{BASE_URL}/auth/login", data={
        "username": "admin' OR '1'='1",
        "password": "test"
    })
    if "用户名不存在" in response.text or "密码错误" in response.text:
        result.add_pass("SQL注入防护")
    else:
        result.add_fail("SQL注入防护", "可能存在注入风险")
except Exception as e:
    result.add_fail("SQL注入防护", str(e))

try:
    response = session.post(f"{BASE_URL}/auth/login", data={
        "username": "<script>alert('xss')</script>",
        "password": "test"
    })
    if "<script>" not in response.text or "用户名不存在" in response.text:
        result.add_pass("XSS防护")
    else:
        result.add_fail("XSS防护", "可能存在XSS风险")
except Exception as e:
    result.add_fail("XSS防护", str(e))

# ==================== 8. 性能测试 ====================
print_section("8. 性能测试")

def test_response_time(url, name, max_time=2.0):
    try:
        start = time.time()
        response = session.get(url)
        duration = time.time() - start
        if response.status_code == 200 and duration < max_time:
            result.add_pass(f"{name} ({duration:.2f}s)")
        elif response.status_code == 200:
            result.add_fail(f"{name}", f"响应时间过长: {duration:.2f}s")
        else:
            result.add_fail(f"{name}", f"状态码: {response.status_code}")
    except Exception as e:
        result.add_fail(name, str(e))

test_response_time(f"{BASE_URL}/admin", "管理员首页响应")
test_response_time(f"{BASE_URL}/admin/users", "用户管理响应")
test_response_time(f"{BASE_URL}/admin/dishes", "菜品管理响应")
test_response_time(f"{BASE_URL}/admin/orders", "订单管理响应")

try:
    start = time.time()
    response = session.get(f"{BASE_URL}/admin/api/stats")
    duration = time.time() - start
    if response.status_code == 200 and duration < 1.0:
        result.add_pass(f"仪表盘API响应 ({duration:.2f}s)")
    elif response.status_code == 200:
        result.add_fail("仪表盘API响应", f"响应时间过长: {duration:.2f}s")
    else:
        result.add_fail("仪表盘API响应", f"状态码: {response.status_code}")
except Exception as e:
    result.add_fail("仪表盘API响应", str(e))

# ==================== 9. 之前问题验证 ====================
print_section("9. 之前问题验证")

try:
    response = session.get(f"{BASE_URL}/auth/login")
    if "password" in response.text.lower() and "用户名" in response.text:
        result.add_pass("登录页面UI正常")
    else:
        result.add_fail("登录页面UI正常", "页面元素缺失")
except Exception as e:
    result.add_fail("登录页面UI正常", str(e))

try:
    response = session.get(f"{BASE_URL}/auth/register")
    if "password" in response.text.lower() and "确认密码" in response.text:
        result.add_pass("注册页面UI正常")
    else:
        result.add_fail("注册页面UI正常", "页面元素缺失")
except Exception as e:
    result.add_fail("注册页面UI正常", str(e))

try:
    response = user_session.get(f"{BASE_URL}/user/home")
    if "status-banner" in response.text or "banner-title" in response.text or "今日可预订" in response.text or "当前不可预订" in response.text:
        result.add_pass("用户首页状态横幅正常")
    else:
        result.add_fail("用户首页状态横幅正常", f"状态横幅缺失 (响应长度: {len(response.text)})")
except Exception as e:
    result.add_fail("用户首页状态横幅正常", str(e))

try:
    response = session.get(f"{BASE_URL}/admin")
    if "近7天订单趋势" in response.text or "热门菜品销量" in response.text:
        result.add_pass("管理员统计图表正常")
    else:
        result.add_fail("管理员统计图表正常", "图表元素缺失")
except Exception as e:
    result.add_fail("管理员统计图表正常", str(e))

try:
    response = session.get(f"{BASE_URL}/admin/orders")
    if "详情" in response.text:
        result.add_pass("订单详情功能存在")
    else:
        result.add_fail("订单详情功能存在", "详情按钮缺失")
except Exception as e:
    result.add_fail("订单详情功能存在", str(e))

# ==================== 输出结果 ====================
success = result.summary()

print("\n📝 测试完成时间:", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

if success:
    print("\n🎉 所有测试通过！系统运行正常。")
    sys.exit(0)
else:
    print("\n⚠️ 部分测试失败，请检查上述错误。")
    sys.exit(1)
