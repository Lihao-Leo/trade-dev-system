"""线索入库：合规过滤（剔免费邮箱域/个人手机号）+ 双层去重 + 航线画像合并"""
import re
from app.db import Session
from app.models.models import Lead

FREE_DOMAINS = re.compile(r"@(qq|163|126|gmail|hotmail|yahoo|foxmail|sina)\.", re.I)
MOBILE = re.compile(r"\b1[3-9]\d{9}\b")

def score(f):
    s = 60
    if f.get("website"): s += 15
    if f.get("legal_rep"): s += 8
    if f.get("province") in ("江苏", "浙江", "广东", "上海", "山东"): s += 10
    if f.get("pol") or f.get("pod") or f.get("lane"): s += 5   # 有真实出运航线信号
    if f.get("commodity"): s += 5
    return round(min(s, 95), 1)

def _merge_lane(lead, f):
    """把一条出运/询盘记录合并进已有线索的航线画像（取更完整的值，日期取较新）"""
    changed = False
    for k in ("pol", "pod", "commodity", "volume"):
        v = (f.get(k) or "").strip()
        if v and not getattr(lead, k, ""):
            setattr(lead, k, v[:200]); changed = True
    pol, pod = (f.get("pol") or "").strip(), (f.get("pod") or "").strip()
    if pol and pod and not lead.lane:
        lead.lane = f"{pol}→{pod}"[:120]; changed = True
    d = (f.get("last_ship_at") or "").strip()
    if d and d > (lead.last_ship_at or ""):
        lead.last_ship_at = d[:30]; changed = True
    return changed

def ingest(rows, source):
    """入库。带航线信息(pol/pod/lane)的行按公司名合并进已有线索（航线画像聚合），
    其余按 公司名+联系人 去重。返回 (added, dup, new_ids, merged)"""
    s = Session()
    added, dup, merged, new_ids = 0, 0, 0, []
    for f in rows:
        if f.get("peer"): continue   # 同行过滤
        comp = f.get("company") or ""
        contact = f.get("contact") or f.get("legal_rep") or ""
        if not comp: continue
        has_lane = bool(f.get("pol") or f.get("pod") or f.get("lane"))
        email = f.get("email") or ""
        if email and (FREE_DOMAINS.search(email) or MOBILE.search(email)):
            email = ""
        # 航线行：同公司直接合并（提单数据同一公司多票/多期导出）
        if has_lane:
            exist = s.query(Lead).filter(Lead.company == comp).first()
            if exist:
                if _merge_lane(exist, f): merged += 1
                if email and not exist.email: exist.email = email
                continue
        # 普通去重：公司名+联系人
        if s.query(Lead).filter(Lead.company == comp, Lead.contact == contact).count():
            dup += 1; continue
        obj = Lead(company=comp[:200], contact=contact[:50], title=(f.get("title") or ("法定代表人" if contact else ""))[:50],
                   email=email[:200], website=(f.get("website") or "")[:200], phone=(f.get("phone") or "")[:100], note=(f.get("note") or "")[:200], industry=f.get("industry", ""), province=f.get("province", "")[:30],
                   pol=(f.get("pol") or "")[:60], pod=(f.get("pod") or "")[:60], lane=(f.get("lane") or "")[:120],
                   commodity=(f.get("commodity") or "")[:100], volume=(f.get("volume") or "")[:60],
                   last_ship_at=(f.get("last_ship_at") or "")[:30],
                   source=source, score=score(f), is_partner=1 if f.get("is_partner") else 0, status="new")
        if not obj.lane and obj.pol and obj.pod:
            obj.lane = f"{obj.pol}→{obj.pod}"[:120]
        s.add(obj); s.flush()
        new_ids.append(obj.id)
        added += 1
    s.commit(); s.close()
    return added, dup, new_ids, merged
