"""货运全球网（GLA glafamily.com）询盘采集器 —— 航线狙击的需求信号源
询盘列表是 Next.js 客户端渲染，必须 Playwright 渲染后解析。
频率纪律：默认只取第1页（每页10条），翻页间隔≥20s；渲染失败不重试猛打。
产出两路：
  1. LaneIntel 情报行：全部询盘（含无公司名的），带 航线/箱量/货描/HS/是否中国起运
  2. lead 行：正文能解析出公司名 且 中国起运 的，交给 ingest 尝试建线索
公开列表不带发帖公司名；登录会话（config/sessions/货运全球网.json，渠道页「去授权」）可解锁更多详情
"""
import re, time
from datetime import datetime

BUSINESS_URL = "https://glafamily.com/en/business?tab=forward_inquires"
SESSION_NAME = "货运全球网"

# 中国起运判定：起运国=China，或正文出现中国主要出运港口
CN_PORTS = re.compile(r"(Shanghai|Ningbo|Shenzhen|Qingdao|Xiamen|Tianjin|Dalian|Guangzhou|Yantian|Shekou|Nansha|Lianyungang|Suzhou|Taicang|Chongqing|Wuhan|Chengdu|Zhengzhou|Shantou|Fuzhou|Beijing|Rizhao|Zhenjiang|Nanjing)", re.I)
MODES = ("SEA", "AIR", "RAIL", "ROAD", "EXPRESS", "TRUCK", "BARGE")
CTNR = re.compile(r"\b(\d{1,3}\s*[xX×*]\s*\d{1,2}\s*'?\s?(?:HC|HQ|GP|RF|NOR|ST|OT|FR|HCREF)?[A-Z']{0,4})")
HS = re.compile(r"HS(?:\s*Code)?[:：]?\s*(\d{4,10})")
CARGO = re.compile(r"(?:Cargo(?:\s+is)?|Goods?|Commodity|DESCRIPTION OF GOODS?)[:：]\s*([^\n]{3,100})")
FROM_TO = re.compile(r"(?:[Ff]rom|Ex|ex)\s+([A-Z][A-Za-z .,'-]{2,30}?)[, ]+\s*(?:to|TO)\s+([A-Z][A-Za-z .,'-]{2,30}?)(?:[,.;\n]|$)")


def parse_subject(text):
    """从询盘正文提取 箱量/货描/HS/具体港口提示"""
    ctnr = " · ".join(dict.fromkeys(m.strip() for m in CTNR.findall(text)) ) [:80]
    hs = ""
    m = HS.search(text)
    if m: hs = m.group(1)[:20]
    cargo = ""
    m = CARGO.search(text)
    if m: cargo = m.group(1).strip()[:150]
    if not cargo:  # 兜底：正文前80字符
        cargo = re.sub(r"\s+", " ", text[:80]).strip()
    pol = pod = ""
    m = FROM_TO.search(text)
    if m:
        pol, pod = m.group(1).strip()[:60], m.group(2).strip()[:60]
    return {"volume": ctnr, "hs_code": hs, "commodity": cargo, "pol_port": pol, "pod_port": pod}


def _parse_feed(text):
    """解析渲染后的 innerText 流。每张卡片结构：
    MODE\\nFrom\\n起运国\\nTo\\n目的国\\nValid Until\\n日期\\nPost Date\\n日期\\nInquiry Subject\\n正文"""
    cards = []
    chunks = text.split("Inquiry Details")
    for ch in chunks:
        m = re.search(r"^\s*(" + "|".join(MODES) + r")\s*$", ch, re.M)
        if not m: continue
        mode = m.group(1)
        def after(label, default=""):
            mm = re.search(re.escape(label) + r"\s*\n([^\n]+)", ch)
            return mm.group(1).strip() if mm else default
        pol_c, pod_c = after("From"), after("To")
        valid_until, post_date = after("Valid Until"), after("Post Date")
        sm = re.search(r"Inquiry Subject\s*\n([\s\S]+)$", ch)
        subject = sm.group(1).strip() if sm else ""
        if not (pol_c and pod_c): continue
        info = parse_subject(subject)
        origin_cn = pol_c.strip().lower() == "china" or bool(CN_PORTS.search(subject))
        d = ""
        for fmt in ("%d-%b-%Y", "%d %b %Y", "%Y-%m-%d"):
            try: d = datetime.strptime(post_date, fmt).strftime("%Y-%m-%d"); break
            except Exception: pass
        cards.append({"mode": mode, "pol_country": pol_c[:60], "pod_country": pod_c[:60],
                      "lane": f"{pol_c}→{pod_c}"[:120], "post_date": d or post_date[:30],
                      "valid_until": valid_until[:30], "is_china_origin": 1 if origin_cn else 0,
                      "raw_text": subject[:4000], **info})
    return cards


def harvest(max_pages=1, page_interval=25, on_progress=None, headless=True):
    """抓询盘流。返回 (intel_cards, lead_rows)：intel 入 lane_intel，lead_rows 交 ingest
    有保存的登录会话则携带（可解锁详情页公司名——规则解析，站点改版需调整）"""
    from playwright.sync_api import sync_playwright
    from app.services.session_service import session_path
    import os
    sp = session_path(SESSION_NAME)
    use_session = os.path.exists(sp)
    cards, lead_rows = [], []
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=headless, args=["--disable-blink-features=AutomationControlled"])
        ctx = b.new_context(storage_state=sp, locale="en-US") if use_session else b.new_context(locale="en-US")
        if not use_session:
            ctx.add_init_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
        page = ctx.new_page()
        for pg in range(1, max_pages + 1):
            if pg > 1: time.sleep(page_interval)   # 频率纪律
            url = BUSINESS_URL if pg == 1 else f"{BUSINESS_URL}&page={pg}"
            if on_progress: on_progress(f"[货运全球网] 渲染询盘列表 第{pg}页")
            page.goto(url, timeout=60000)
            page.wait_for_timeout(9000)
            txt = page.evaluate("() => document.body ? document.body.innerText : ''")
            got = _parse_feed(txt)
            if on_progress: on_progress(f"[货运全球网] 第{pg}页解析出 {len(got)} 条询盘")
            cards.extend(got)
        # 登录态下尝试逐条打开详情抓公司名（公开未登录无公司名，跳过）
        if use_session:
            if on_progress: on_progress("[货运全球网] 检测到授权会话，尝试详情页提取发帖公司")
            for c in cards[:10]:
                try:
                    detail = _probe_detail(page, c)
                    if detail and detail.get("company"):
                        c["company"] = detail["company"]
                        if detail.get("email"): c["email"] = detail["email"]
                        if c.get("is_china_origin"):
                            lead_rows.append({"company": detail["company"][:200], "contact": detail.get("contact", ""),
                                              "email": detail.get("email", ""), "industry": "",
                                              "pol": c["pol_country"], "pod": c["pod_country"], "lane": c["lane"],
                                              "commodity": c.get("commodity", ""), "volume": c.get("volume", ""),
                                              "last_ship_at": c.get("post_date", ""), "source": SESSION_NAME})
                except Exception:
                    continue
        b.close()
    cn = sum(1 for c in cards if c["is_china_origin"])
    if on_progress: on_progress(f"[货运全球网] 共 {len(cards)} 条询盘，中国起运 {cn} 条（航线狙击高优先级）")
    return cards, lead_rows


def _probe_detail(page, card):
    """点开询盘详情按钮，读取弹层里的公司/联系方式（结构未知，宽松提取）"""
    for btn in page.locator("button", has_text="Inquiry Details").all()[:10]:
        try:
            btn.click(timeout=3000)
            page.wait_for_timeout(2500)
            t = page.evaluate("() => document.body.innerText")
            m = re.search(r"([\w .,&'-]{3,60}(?:Co\.?,?\s?Ltd|Co\.?,?\s?LTD|Ltd\.?|LLC|Inc\.?|GmbH|S\.A\.|PTE|Pvt|Limited|Company|Corp)[\w .]*)", t)
            email = ""
            me = re.search(r"([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})", t)
            if me: email = me.group(1)
            page.keyboard.press("Escape")
            page.wait_for_timeout(800)
            if m or email:
                return {"company": (m.group(1).strip() if m else ""), "email": email, "contact": ""}
        except Exception:
            continue
    return None


def save_intel(cards, source="货运全球网"):
    """去重入库 lane_intel。返回 new_count"""
    import hashlib
    from app.db import Session
    from app.models.models import LaneIntel
    s = Session()
    new = 0
    for c in cards:
        fp = hashlib.md5((c.get("mode", "") + "|" + c.get("pol_country", "") + "|" + c.get("pod_country", "") +
                          "|" + re.sub(r"\s+", " ", c.get("raw_text", ""))[:120].strip()).encode()).hexdigest()
        if s.query(LaneIntel).filter(LaneIntel.fingerprint == fp).count():
            continue
        s.add(LaneIntel(mode=c.get("mode", ""), pol_country=c.get("pol_country", ""), pod_country=c.get("pod_country", ""),
                        pol_port=c.get("pol_port", ""), pod_port=c.get("pod_port", ""), lane=c.get("lane", ""),
                        commodity=c.get("commodity", ""), volume=c.get("volume", ""), hs_code=c.get("hs_code", ""),
                        is_china_origin=c.get("is_china_origin", 0), post_date=c.get("post_date", ""),
                        valid_until=c.get("valid_until", ""), raw_text=c.get("raw_text", ""),
                        fingerprint=fp, source=source))
        new += 1
    s.commit(); s.close()
    return new
