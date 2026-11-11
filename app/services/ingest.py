"""线索入库：合规过滤（剔免费邮箱域/个人手机号）+ 双层去重"""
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
    return round(min(s, 95), 1)

def ingest(rows, source):
    s = Session()
    added, dup, new_ids = 0, 0, []
    for f in rows:
        if f.get("peer"): continue   # 同行过滤
        comp = f.get("company") or ""
        contact = f.get("contact") or f.get("legal_rep") or ""
        if not comp: continue
        # 去重：公司名+联系人
        if s.query(Lead).filter(Lead.company == comp, Lead.contact == contact).count():
            dup += 1; continue
        email = f.get("email") or ""
        if email and (FREE_DOMAINS.search(email) or MOBILE.search(email)):
            email = ""
        obj = Lead(company=comp[:200], contact=contact[:50], title=(f.get("title") or ("法定代表人" if contact else ""))[:50],
                   email=email[:200], website=(f.get("website") or "")[:200], phone=(f.get("phone") or "")[:100], note=(f.get("note") or "")[:200], industry=f.get("industry", ""), province=f.get("province", "")[:30],
                   source=source, score=score(f), is_partner=1 if f.get("is_partner") else 0, status="new")
        s.add(obj); s.flush()
        new_ids.append(obj.id)
        added += 1
    s.commit(); s.close()
    return added, dup, new_ids
