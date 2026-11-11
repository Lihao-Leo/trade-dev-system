"""探迹拓客真实采集器（Playwright 有头带会话，频率纪律：翻页间隔≥10s，单次≤3页）"""
import re, time
from urllib.parse import quote

RESULT_URL = "https://sales.tungee.com/find-enterprise/results?key="

def parse_card(text):
    def g(p):
        m = re.search(p, text)
        return m.group(1).strip() if m else ""
    addr = g(r"注册地址：([^\n]{4,60})")
    return {
        "company": g(r"([\u4e00-\u9fa5A-Za-z0-9（）()]+有限公司)"),
        "legal_rep": g(r"法定代表人：(\S{2,5})"),
        "capital": g(r"注册资本：([\d.]+万[人民币]*)"),
        "founded": g(r"成立时间：([\d-]+)"),
        "revenue": g(r"年营业额：([\d万-]+)"),
        "website": g(r"(?:https?://)?([a-zA-Z0-9.-]+\.(?:com|cn|net|com\.cn))"),
        "province": next((p for p in ["上海","北京","天津","重庆","河北","山西","辽宁","吉林","黑龙江","江苏","浙江","安徽","福建","江西","山东","河南","湖北","湖南","广东","海南","四川","贵州","云南","陕西","甘肃","青海","台湾","内蒙古","广西","西藏","宁夏","新疆"] if addr.startswith(p) or p in addr[:12]), ""),
    }

def collect(keyword, max_cards=10, max_pages=1, page_interval=15, on_progress=None, headless=False):
    """返回线索列表；on_progress(msg) 用于任务日志"""
    from playwright.sync_api import sync_playwright
    leads, seen = [], set()
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=headless, args=["--disable-blink-features=AutomationControlled"])
        ctx = b.new_context(storage_state="config/sessions/探迹.json", locale="zh-CN")
        page = ctx.new_page()
        page.add_init_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
        for pg in range(1, max_pages + 1):
            if pg > 1:  # 频率纪律：翻页间隔
                time.sleep(page_interval)
            url = RESULT_URL + quote(keyword) + (f"&page={pg}" if pg > 1 else "")
            if on_progress: on_progress(f"[探迹] 打开结果页 第{pg}页")
            page.goto(url, timeout=60000)
            page.wait_for_timeout(12000)
            cards = page.evaluate("""() => {
              const out = [];
              for (const a of document.querySelectorAll('h3 a, h3')) {
                const t = (a.textContent||'').trim();
                if (!t.includes('有限公司')) continue;
                let el = a, card = null;
                for (let i=0;i<8&&el;i++){ if ((el.textContent||'').includes('法定代表人')) { card = el; break; } el = el.parentElement; }
                if (card) {
                  const site = card.querySelector("a[href*='http']");
                  out.push({ name: t, text: card.innerText.slice(0,500), site: site ? site.href : '' });
                }
              }
              return out.slice(0, 12);
            }""")
            for c in cards:
                f = parse_card(c["text"])
                if not f["company"] or f["company"] in seen: continue
                seen.add(f["company"])
                f["source"] = "探迹"
                if c["site"] and not f["website"]: f["website"] = c["site"]
                leads.append(f)
            if on_progress: on_progress(f"[探迹] 第{pg}页解析出 {len(cards)} 家，累计 {len(leads)} 条")
            if len(cards) == 0: break
        b.close()
    return leads
