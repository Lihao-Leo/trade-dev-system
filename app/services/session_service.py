"""渠道授权登录服务 —— 零密码模式
流程：
1. 后端用 Playwright 打开有头浏览器（headless=False），停在渠道登录页
2. 用户在弹出的浏览器里手动登录（输验证码/扫码都行）
3. 后端轮询登录成功的标记（URL 或页面元素），成功即 storage_state 存 cookie
4. 之后 collectors 抓取时加载该 storage_state，即"带登录态爬取"
5. 会话过期 → 任务暂停并通知重新授权，绝不存密码
真实采集需安装 playwright（.venv/bin/pip install playwright && .venv/bin/playwright install chromium）
"""
import os, json, time
from datetime import datetime

SESSIONS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "config", "sessions")
LOGIN_URLS = {
    "探迹": "https://www.tungee.com/login",
    "政采网": None,          # http 渠道，无需登录
    "企业名录": None,
    "招投标": None,
    "跨境魔方": "https://www.kjmf.com/login",
    "货运全球网": "https://glafamily.com/en/login",   # GLA 会员登录，解锁询盘详情公司名
}
LOGIN_SUCCESS_MARKERS = {  # 登录成功判定：URL 包含 或 页面出现元素
    "探迹": {"url_contains": "user.tungee.com", "selector": None},
    "跨境魔方": {"url_contains": "home", "selector": None},
    "货运全球网": {"url_contains": "home", "selector": None},
}

def session_path(name): return os.path.join(SESSIONS_DIR, f"{name}.json")

def auth_status(name):
    p = session_path(name)
    if not os.path.exists(p):
        return {"authorized": False, "need_login": LOGIN_URLS.get(name) is not None}
    mt = datetime.fromtimestamp(os.path.getmtime(p))
    age_h = (datetime.now() - mt).total_seconds() / 3600
    return {
        "authorized": True, "need_login": True,
        "saved_at": mt.strftime("%Y-%m-%d %H:%M"), "age_hours": round(age_h, 1),
        "healthy": age_h < 72,  # 超过72h标记疑似过期
    }

def authorize(name, timeout_s=300):
    """打开有头浏览器等待用户登录，成功后保存会话。阻塞式，建议由前端触发后轮询 auth-status。"""
    url = LOGIN_URLS.get(name)
    if not url:
        return {"ok": False, "msg": f"{name} 为无需登录的渠道"}
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False)
        ctx = browser.new_context()
        page = ctx.new_page()
        page.goto(url)
        marker = LOGIN_SUCCESS_MARKERS.get(name, {})
        deadline = time.time() + timeout_s
        ok = False
        while time.time() < deadline:
            cur = page.url
            if marker.get("url_contains") and marker["url_contains"] in cur:
                ok = True; break
            if marker.get("selector") and page.locator(marker["selector"]).count() > 0:
                ok = True; break
            time.sleep(2)
        if ok:
            ctx.storage_state(path=session_path(name))
        browser.close()
    return {"ok": ok, "msg": "登录态已保存，之后采集自动携带" if ok else "等待登录超时"}

def load_session(name):
    """collectors 抓取时调用：返回带登录态的 browser context 参数"""
    p = session_path(name)
    return {"storage_state": p} if os.path.exists(p) else {}
