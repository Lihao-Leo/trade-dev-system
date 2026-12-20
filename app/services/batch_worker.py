"""批量任务 worker：深挖补全 / 邮箱校验 / 无邮箱清理
设计：全局单飞（同一时刻只有一个批量任务，避免打爆搜索与LLM额度）、限速、进度可查。
深挖结果统一走 _apply_enrich 落库（含证据链），采集任务自动串联与 AI 拓客共用同一入口。
"""
import json
import threading
import time
from datetime import datetime

_state = {"kind": "", "running": False, "done": 0, "total": 0, "current": "", "found": 0, "msg": ""}
_lock = threading.Lock()
_REG = threading.Lock()   # 保护 _state 并发更新


def status(kind: str = "") -> dict:
    """返回进度；kind 非空时 running 仅在该任务类型运行时为真"""
    with _REG:
        s = dict(_state)
    if kind:
        s["running"] = bool(s["running"] and s["kind"] == kind)
    return s


def _start(kind: str, limit: int, job) -> tuple[bool, str]:
    with _lock:
        if _state["running"]:
            return False, f"已有批量任务在执行（{_state['kind']}，{_state['done']}/{_state['total']}），请稍后再试"
        _state.update(kind=kind, running=True, done=0, total=0, current="", found=0,
                      msg=f"启动中（本批最多 {limit} 条）")
    threading.Thread(target=job, args=(max(1, min(int(limit or 10), 500)),), daemon=True).start()
    return True, "批量任务已启动（限速运行，可到页面查看进度）"


def _prog(done: int, total: int, current: str):
    with _REG:
        _state.update(done=done, total=total, current=current[:120])


def _finish(kind: str, msg: str):
    with _REG:
        if _state["kind"] == kind:
            _state.update(running=False, msg=msg[:300], current="")


def _pick_ids(kind: str, limit: int) -> list[int]:
    """按任务类型挑线索：深挖/清理→缺邮箱高评分优先；校验→有邮箱但未确认有效"""
    from sqlalchemy import or_
    from app.db import Session
    from app.models.models import Lead
    s = Session()
    try:
        q = s.query(Lead).filter(Lead.is_partner == 0, Lead.status != "blacklist")
        if kind == "verify":
            q = q.filter(Lead.email != "", or_(Lead.email_valid.is_(None),
                                              ~Lead.email_valid.in_(("valid", "catchall"))))
        else:   # enrich / cleanup：缺邮箱优先补全
            q = q.filter(or_(Lead.email == "", Lead.email.is_(None)))
            if kind == "enrich":
                q = q.order_by(Lead.score.desc(), Lead.id.desc())
            else:   # cleanup：老线索先清
                q = q.order_by(Lead.id.asc())
        rows = q.limit(limit).all()
        return [r.id for r in rows]
    finally:
        s.close()


def _apply_enrich(lead_id: int, r: dict) -> bool:
    """把 enrich_agent 结果落到线索（含证据链），返回是否获得可触达邮箱"""
    from app.db import Session
    from app.models.models import Lead
    from app.services.verify import verify
    ok = False
    s = Session()
    try:
        l = s.get(Lead, lead_id)
        if not l:
            return False
        if r.get("website"):
            l.website = str(r["website"])[:200]
        if r.get("phones"):
            l.phone = str(r["phones"][0])[:100]
        if r.get("address"):
            l.address = str(r["address"])[:200]
        src = r.get("email_sources") or {}
        if r.get("emails"):
            l.email = str(r["emails"][0])[:200]
            ev = src.get(l.email) or {}
            l.email_source_url = str(ev.get("url") or (f"https://{r.get('website')}" if r.get("website") else ""))[:300]
            l.email_evidence = str(ev.get("snippet") or "")[:500]
        if r.get("trace"):
            l.enrich_trace = json.dumps(r["trace"], ensure_ascii=False)[:2000]
        if l.email:
            vr = verify(l.email)
            l.email_valid = vr["result"]
            l.email_verified_at = datetime.now().strftime("%Y-%m-%d %H:%M")
            if vr["result"] in ("valid", "catchall"):
                l.status = "ready"
                ok = True
        s.commit()
    finally:
        s.close()
    return ok


def _enrich_job(limit: int):
    from app.services.enrich import enrich_agent
    from app.db import Session
    from app.models.models import Lead
    try:
        ids = _pick_ids("enrich", limit)
        with _REG:
            _state["total"] = len(ids)
        got = 0
        for j, lid in enumerate(ids):
            s = Session()
            company = ""
            l = s.get(Lead, lid)
            if l:
                company = l.company
            s.close()
            _prog(j, len(ids), f"深挖 {company}")
            try:
                r = enrich_agent(company)
                if _apply_enrich(lid, r):
                    got += 1
                    with _REG:
                        _state["found"] += 1
            except Exception:
                pass
            if j < len(ids) - 1:
                time.sleep(15)   # 频率纪律：深挖间隔≥15s
        _finish("enrich", f"完成：深挖 {len(ids)} 条，{got} 条获得可触达邮箱（宁缺毋滥，其余保持缺邮箱状态）")
    except Exception as e:
        _finish("enrich", f"异常中断: {str(e)[:200]}")


def _verify_job(limit: int):
    from app.services.verify import verify
    from app.db import Session
    from app.models.models import Lead
    try:
        ids = _pick_ids("verify", limit)
        with _REG:
            _state["total"] = len(ids)
        got = 0
        for j, lid in enumerate(ids):
            s = Session()
            l = s.get(Lead, lid)
            email = l.email if l else ""
            company = l.company if l else ""
            s.close()
            _prog(j, len(ids), f"校验 {company} ← {email}")
            if not email:
                continue
            vr = verify(email)
            s = Session()
            l = s.get(Lead, lid)
            if l:
                l.email_valid = vr["result"]
                l.email_verified_at = datetime.now().strftime("%Y-%m-%d %H:%M")
                if vr["result"] in ("valid", "catchall"):
                    l.status = "ready"
                    got += 1
            s.commit()
            s.close()
        _finish("verify", f"完成：校验 {len(ids)} 条，{got} 条确认可触达")
    except Exception as e:
        _finish("verify", f"异常中断: {str(e)[:200]}")


def _cleanup_job(limit: int):
    """无邮箱线索：先补挖一轮，仍无邮箱则连同文案/跟进记录一并删除"""
    from app.services.enrich import enrich_agent
    from app.db import Session
    from app.models.models import Lead, Copy, FollowUp
    try:
        ids = _pick_ids("cleanup", limit)
        with _REG:
            _state["total"] = len(ids)
        dug = deleted = kept = 0
        for j, lid in enumerate(ids):
            s = Session()
            l = s.get(Lead, lid)
            company = l.company if l else ""
            s.close()
            _prog(j, len(ids), f"清理核查 {company}")
            dug += 1
            try:
                r = enrich_agent(company)
                _apply_enrich(lid, r)
            except Exception:
                pass
            s = Session()
            l = s.get(Lead, lid)
            if l and not l.email:   # 补挖一轮仍无邮箱 → 删除
                s.query(Copy).filter(Copy.lead_id == lid).delete()
                s.query(FollowUp).filter(FollowUp.lead_id == lid).delete()
                s.delete(l)
                deleted += 1
            else:
                kept += 1
            s.commit()
            s.close()
            if j < len(ids) - 1:
                time.sleep(15)   # 频率纪律
        _finish("cleanup", f"完成：核查 {dug} 条，补挖成功保留 {kept} 条，删除无邮箱 {deleted} 条")
    except Exception as e:
        _finish("cleanup", f"异常中断: {str(e)[:200]}")


def start_enrich(limit: int = 10):
    return _start("enrich", limit, _enrich_job)


def start_verify(limit: int = 20):
    return _start("verify", limit, _verify_job)


def start_cleanup(limit: int = 100):
    return _start("cleanup", limit, _cleanup_job)
