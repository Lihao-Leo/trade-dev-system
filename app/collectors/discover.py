"""搜索发现渠道：Serper 按行业×地区发现制造企业官网（Agent 时代的批量获客）
组合查询矩阵：行业 × 地区，每次消耗1次Serper额度，约产出3-6家企业
"""
import re, json, os
import requests

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
BAD = re.compile(r"(b2b|qcc|tianyancha|aiqicha|qichacha|1688|alibaba|made-in-china|mouser|arrow|dzsc|hqew|supplyframe|te\.com|zhaopin|liepin|job|baike|weixin|douyin|bilibili|zhihu|amazon|digikey|lcsc|emasd)", re.I)
COMPANY = re.compile(r"([\u4e00-\u9fa5A-Za-z0-9（）()·]{4,40}(?:有限公司|股份有限公司|集团有限公司))")

def _key():
    p = os.path.join(os.path.dirname(__file__), "..", "..", "config", ".env.json")
    return json.load(open(p)).get("SERPER_API_KEY") if os.path.exists(p) else None

def discover(industry, province, max_results=10, on_progress=None):
    key = _key()
    if not key:
        if on_progress: on_progress("[搜索发现] 未配置 SERPER_API_KEY")
        return []
    queries = [f'{province} {industry} 制造有限公司 官网', f'{province} {industry} 出口 生产厂家 网站']
    rows, seen = [], set()
    for q in queries:
        try:
            r = requests.post("https://google.serper.dev/search",
                              headers={"X-API-KEY": key, "Content-Type": "application/json"},
                              json={"q": q, "num": max_results}, timeout=15)
            if on_progress: on_progress(f"[搜索发现] 查询「{q}」")
            for h in r.json().get("organic", []):
                t, link = h.get("title", ""), h.get("link", "")
                if BAD.search(link) or BAD.search(t): continue
                m = COMPANY.search(t)
                dom = re.match(r"https?://([^/]+)", link)
                if not m or not dom or dom.group(1) in seen: continue
                seen.add(dom.group(1))
                rows.append({"company": m.group(1)[:200], "contact": "", "industry": industry,
                             "province": province, "source": "搜索发现",
                             "email": "", "website": dom.group(1)[:200]})
        except Exception as e:
            if on_progress: on_progress(f"[搜索发现] 查询异常: {str(e)[:60]}")
    if on_progress: on_progress(f"[搜索发现] 发现 {len(rows)} 家企业（已过滤平台站）")
    return rows
