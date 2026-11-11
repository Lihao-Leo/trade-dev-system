"""货运展会展商采集器：解析展会官网展商名录（当前源：transport logistic China）
同行过滤：物流/货代/航运/航司/机场等打 peer 标记，默认排除（润衡目标客户=出口制造/贸易企业）
"""
import re, time
import requests

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15) AppleWebKit/537.36"}
SOURCES = {
    "transport-logistic-china": {
        "name": "transport logistic China 慕尼黑上海物流展",
        "urls": ["https://www.transportlogistic-china.com/exhibitor-directory",
                 "https://www.air-cargo-china.com/exhibitor-directory"],
    },
}
PEER_KW = re.compile(r"(物流|货代|货运| forwarding|Forwarding|Shipping|Airline|Airport|航空|航运|海运|Express|Logistics|Cargo|港口|码头|Port|rail|Rail|Container|集装箱|船|Shipping Line|Customs|报关|仓储|Warehouse)", re.I)

def harvest(source="transport-logistic-china", max_pages=3, on_progress=None):
    cfg = SOURCES[source]
    names = set()
    s = requests.Session(); s.headers.update(UA)
    for url in cfg["urls"]:
        try:
            if on_progress: on_progress(f"[展会] 抓取 {url}")
            r = s.get(url, timeout=15)
            if r.status_code != 200: continue
            found = re.findall(r'<img src="https://[^"]+" alt="([^"]{2,80})"', r.text)
            found = [n.strip() for n in found if n.strip() and len(n.strip()) >= 2]
            if on_progress: on_progress(f"[展会] {url} 解析出 {len(found)} 家展商（规则解析）")
            names.update(found)
        except Exception as e:
            if on_progress: on_progress(f"[展会] {url} 抓取失败: {str(e)[:60]}（规则失效可走 LLM 兜底）")
    rows = []
    for n in sorted(names):
        peer = bool(PEER_KW.search(n))
        rows.append({"company": n[:200], "contact": "", "industry": "货运展会",
                     "province": "", "source": "货运展会", "peer": peer,
                     "email": "", "website": ""})
    if on_progress: on_progress(f"[展会] 共 {len(rows)} 家，其中同行 {sum(1 for r in rows if r['peer'])} 家将被过滤")
    return rows
