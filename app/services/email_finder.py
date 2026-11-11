"""邮箱挖掘：官网爬取 → 模式推导 → MX 校验 → 搜索引擎兜底
策略（合规：仅企业公开邮箱，剔除免费域与个人手机号）：
1. 官网抓取首页 + /contact /about /about-us /contact-us 页，正则提取邮箱
2. 官网无邮箱 → 模式推导 info@域名 / sales@域名，MX 校验通过才保留
3. 官网拿不到 → 搜索引擎兜底（配置 SERPER_API_KEY 后启用）
"""
import json, os, re
import requests

FREE = re.compile(r"@(qq|163|126|gmail|hotmail|yahoo|foxmail|sina|outlook)\.", re.I)
EMAIL = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
CRAWL_PATHS = ["", "/contact", "/contact-us", "/about", "/about-us", "/lianxi"]

def _env(key):
    p = os.path.join(os.path.dirname(__file__), "..", "..", "config", ".env.json")
    if os.path.exists(p):
        try: return json.load(open(p)).get(key)
        except Exception: return None

def mx_ok(domain):
    try:
        import dns.resolver
        return bool(dns.resolver.resolve(domain, "MX"))
    except Exception:
        return False

def from_website(website):
    """从官网页面抓邮箱"""
    if not website: return ""
    url = website if website.startswith("http") else "https://" + website
    emails = set()
    for path in CRAWL_PATHS:
        try:
            r = requests.get(url + path, timeout=8, headers={"User-Agent": "Mozilla/5.0 (Macintosh)"}, verify=False)
            if r.status_code == 200:
                for e in EMAIL.findall(r.text):
                    if not FREE.search(e.lower()) and not e.lower().endswith((".png", ".jpg", ".gif")):
                        emails.add(e.lower())
            if emails: break
        except Exception:
            continue
    for e in sorted(emails, key=lambda x: (not x.startswith(("info", "sales", "export", "trade")), len(x))):
        return e
    return ""

def derive_pattern(website, contact_pinyin=""):
    """模式推导 + MX 校验"""
    if not website: return ""
    domain = website.replace("https://", "").replace("http://", "").split("/")[0]
    for prefix in (["info", "sales", "export"] + ([contact_pinyin] if contact_pinyin else [])):
        cand = f"{prefix}@{domain}"
        if mx_ok(domain): return cand
    return ""

def search_free(company):
    """免费搜索兜底：ddgs 多后端（bing/google/duckduckgo），无需任何 Key"""
    try:
        from ddgs import DDGS
        emails = set()
        with DDGS() as d:
            for backend in ("bing", "google"):
                try:
                    hits = list(d.text(f'"{company}" email OR 邮箱 OR contact', backend=backend, max_results=8))
                except Exception:
                    continue
                for h in hits:
                    for e in EMAIL.findall(str(h)):
                        if not FREE.search(e.lower()):
                            emails.add(e.lower())
                if emails: break
        if emails:
            return {"email": sorted(emails, key=len)[0], "via": "免费搜索(Bing/Google)", "msg": f"免费搜索命中 {len(emails)} 个邮箱"}
        return None
    except ImportError:
        return None

def search_fallback(company):
    """先免费（ddgs），不行再 Serper（Google API，注册送2500次，需配 Key）"""
    r = search_free(company)
    if r: return r
    key = _env("SERPER_API_KEY")
    if not key:
        return {"email": "", "msg": "官网与免费搜索均未找到邮箱（可配 Serper Key 增加谷歌兜底）"}
    try:
        r = requests.post("https://google.serper.dev/search",
                          headers={"X-API-KEY": key, "Content-Type": "application/json"},
                          json={"q": f'"{company}" email OR 邮箱 OR contact', "num": 10}, timeout=10)
        hits = EMAIL.findall(r.text)
        hits = [h.lower() for h in hits if not FREE.search(h.lower())]
        return {"email": hits[0] if hits else "", "msg": f"搜索兜底命中 {len(hits)} 个邮箱" if hits else "搜索兜底未命中"}
    except Exception as e:
        return {"email": "", "msg": f"搜索兜底异常: {str(e)[:80]}"}

def find(website, company, contact=""):
    r = from_website(website)
    if r: return {"email": r, "via": "官网爬取", "msg": f"从官网找到 {r}"}
    r2 = derive_pattern(website)
    if r2: return {"email": r2, "via": "域名推导+MX校验", "msg": f"官网无邮箱，推导 {r2} 且 MX 校验通过（发送前人工确认）"}
    r3 = search_fallback(company)
    if r3["email"]: r3["via"] = "搜索引擎"
    return r3
