"""billofladingdata.com US Customs AMS 提单 API 适配器 —— 航线狙击的真实数据源
数据链路：美国进口提单(type=imp) → shipper(中国出口商=润衡目标客户) → 航线画像入 leads
字段映射：shipper→company / port_of_loading→pol / port_of_discharge→pod
         hs_code+description→commodity / quantity+weight→volume / shipment_date→last_ship_at
         consignee(美国买家)→note（重要销售情报：知道客户在给谁供货）
计费：2 credits/条返回记录（注册送1000），由 max_records 控制预算
API Key：config/.env.json 的 BOL_API_KEY（API配置页可填）
"""
import re, requests

API_URL = "https://tradedata.billofladingdata.com/partner-api/US/shipping-records"
CREDITS_PER_RECORD = 2
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15) AppleWebKit/537.36"}

# 同行过滤：货代/物流公司不是润衡目标客户（出口制造商/贸易商才是）
PEER_KW = re.compile(r"(forwarding|logistics|freight|shipping|cargo|transport|express|carrier|trucking|warehouse|drayage|customs broker|货代|物流|货运)", re.I)

def _key():
    import os, json
    p = os.path.join(os.path.dirname(__file__), "..", "..", "config", ".env.json")
    return json.load(open(p)).get("BOL_API_KEY") if os.path.exists(p) else None


def _record_to_row(rec):
    """单条提单 → ingest 行（中国出口商视角）。返回 None 表示跳过"""
    shipper = (rec.get("shipper") or "").strip()
    if not shipper or PEER_KW.search(shipper):
        return None
    pol = (rec.get("port_of_loading") or "").strip().title()[:60]
    pod = (rec.get("port_of_discharge") or "").strip().title()[:60]
    qty, unit = rec.get("quantity"), (rec.get("unit") or "").strip()
    weight = rec.get("weight_kg")
    vol = []
    if qty: vol.append(f"{qty:g}{(' ' + unit) if unit else ''}")
    if weight: vol.append(f"{weight:g}kg")
    desc = re.sub(r"\s+", " ", (rec.get("description") or "")).strip()[:100]
    note_parts = []
    if rec.get("consignee"): note_parts.append(f"美国买家: {rec['consignee'].strip()[:80]}")
    if rec.get("bill_of_lading"): note_parts.append(f"B/L {rec['bill_of_lading'].strip()[:30]}")
    val = rec.get("estimated_value_usd")
    if val: note_parts.append(f"货值约 ${val:,.0f}")
    return {
        "company": shipper.title()[:200],
        "pol": pol, "pod": pod,
        "lane": f"{pol}→{pod}"[:120] if pol and pod else "",
        "commodity": ((f"HS{rec.get('hs_code')} " if rec.get("hs_code") else "") + desc)[:100],
        "volume": " / ".join(vol)[:60],
        "last_ship_at": (rec.get("shipment_date") or "")[:30],
        "note": " · ".join(note_parts)[:200],
        "website": "", "email": "", "contact": "", "industry": "", "province": "",
        "source": "提单数据",
    }


def harvest(hs_codes=None, date_from="", date_to="", max_records=20, on_progress=None):
    """拉美国进口提单。hs_codes: 6-8位HS列表（如 ["940360"] 家具）；返回 (rows, meta)
    meta: {"fetched": n, "credits_est": n*2, "skipped_peer": n}"""
    key = _key()
    if not key:
        raise RuntimeError("未配置 BOL_API_KEY（API配置页填入，billofladingdata.com 注册送1000 credits）")
    body = {"type": "imp", "page": 1, "page_size": max_records}
    if hs_codes: body["hs_codes"] = [h.strip() for h in hs_codes if h.strip()]
    if date_from: body["date_from"] = date_from
    if date_to: body["date_to"] = date_to
    if on_progress: on_progress(f"[提单数据] 请求 US AMS 提单 HS={'/'.join(hs_codes) or '不限'} 预算≈{max_records*CREDITS_PER_RECORD} credits")
    r = requests.post(API_URL, headers={"api-key": key, "Content-Type": "application/json", **UA},
                      json=body, timeout=60)
    if r.status_code in (401, 403):
        raise RuntimeError("API Key 无效或未授权，请到 API配置页检查 BOL_API_KEY")
    if r.status_code == 402:
        raise RuntimeError(f"credits 不足：{r.text[:150]}")
    if r.status_code >= 400:
        raise RuntimeError(f"API 返回 {r.status_code}: {r.text[:200]}")
    payload = r.json()
    # 防御性解析：data 可能是列表或带 records/items 键的字典
    data = payload.get("data", payload)
    if isinstance(data, dict):
        for k in ("records", "items", "results", "shipments"):
            if isinstance(data.get(k), list):
                data = data[k]; break
    if not isinstance(data, list):
        raise RuntimeError(f"响应结构非预期，首键: {list(payload.keys())[:8]}")
    rows, skipped = [], 0
    for rec in data[:max_records]:
        row = _record_to_row(rec)
        if row: rows.append(row)
        else: skipped += 1
    meta = {"fetched": len(data), "credits_est": len(data) * CREDITS_PER_RECORD,
            "skipped_peer": skipped, "rows": len(rows)}
    if on_progress: on_progress(f"[提单数据] 取回 {len(data)} 条提单（同行过滤 {skipped}），可入库 {len(rows)} 家出口商")
    return rows, meta
