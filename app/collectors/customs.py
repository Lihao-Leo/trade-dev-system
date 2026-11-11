"""海关高级认证企业（AEO）公示名单采集
反爬：瑞数类WAF JS挑战 —— 用真实浏览器执行通过 + 拟人化操作（随机延时/滚动/鼠标轨迹）
产出：企业名称列表（无邮箱，后续用 Agent 深挖补全）
"""
import re, time, random
from urllib.parse import quote

URL = "https://credit.customs.gov.cn/ccppwebserver/pages/ccpp/html/generalCertification.html"

def _human_delay(a=2, b=5): time.sleep(random.uniform(a, b))

def collect(max_pages=3, on_progress=None, headless=False, manual_wait=0):
    """on_progress(msg) 回调；manual_wait>0 时留时间人工过验证码"""
    from playwright.sync_api import sync_playwright
    rows, seen = [], set()
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=headless, args=["--disable-blink-features=AutomationControlled"])
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN",
                            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
        page = ctx.new_page()
        page.add_init_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
        if on_progress: on_progress("[海关认证] 打开公示页，等待WAF挑战自动通过…")
        page.goto(URL, timeout=60000)
        _human_delay(4, 6)
        # WAF挑战通过后页面会自动刷新；检测是否仍停在挑战页
        for attempt in range(3):
            content = page.content()
            if "有限公司" in content or "认证" in page.title():
                break
            if on_progress: on_progress(f"[海关认证] WAF挑战中… 第{attempt+1}次等待")
            _human_delay(5, 8)
        # 需要人工验证时留窗口
        if manual_wait > 0:
            if on_progress: on_progress(f"[海关认证] 预留 {manual_wait}s 人工处理验证码（如有）")
            _human_delay(manual_wait, manual_wait + 2)
        for pg in range(1, max_pages + 1):
            if pg > 1:
                _human_delay(4, 7)   # 频率纪律：翻页间隔≥4s随机
                # 尝试常见分页：下一页按钮
                clicked = False
                for sel in ["text=下一页", "a:has-text('下一页')", ".next", "li.next a"]:
                    try:
                        el = page.locator(sel).first
                        if el.is_visible():
                            el.click(); clicked = True; break
                    except Exception: continue
                if not clicked:
                    if on_progress: on_progress(f"[海关认证] 第{pg}页无下一页按钮，采集结束")
                    break
                _human_delay(3, 5)
            html = page.content()
            # 企业名抽取：多种结构兜底
            names = re.findall(r"([\u4e00-\u9fa5（）()A-Za-z0-9]{6,40}(?:有限公司|股份有限公司|集团有限公司))", html)
            names = [n.strip() for n in names if n.strip() not in seen]
            new = [n for n in names if n not in seen]
            for n in new: seen.add(n)
            if on_progress: on_progress(f"[海关认证] 第{pg}页 解析出 {len(new)} 家（累计 {len(seen)}）")
            if not new: break
        b.close()
    for n in seen:
        rows.append({"company": n[:200], "contact": "", "industry": "海关高级认证", "province": "",
                     "source": "海关认证", "email": "", "website": ""})
    if on_progress: on_progress(f"[海关认证] 共 {len(rows)} 家企业（无邮箱，待Agent深挖/搜索发现补全）")
    return rows
