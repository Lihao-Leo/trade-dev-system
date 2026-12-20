"""回信工作台：IMAP 收信 → LLM 分类 → 自动动作
分类：inquiry(询盘/意向) / unsubscribe(退订) / auto(自动回复) / noise(广告无关)
自动动作：
- unsubscribe → 抑制列表 + 线索拉黑（兑现「回复UNSUBSCRIBE即退订」的合规承诺）
- inquiry → 线索标记已回复 + 跟进记录 + LLM 回复草稿（人工审核后发送）
- auto/noise → 仅归档，不打扰业务员
"""
import email
import imaplib
import json
import re
import threading
from datetime import datetime, timedelta
from email.header import decode_header
from email.utils import parseaddr

_scan = {"running": False, "msg": "", "scanned": 0, "new": 0}
_reg = threading.Lock()


def status() -> dict:
    with _reg:
        return dict(_scan)


def _cfg() -> dict:
    import os
    p = os.path.join(os.path.dirname(__file__), "..", "..", "config", ".env.json")
    cfg = json.load(open(p)) if os.path.exists(p) else {}
    return {
        "host": cfg.get("IMAP_HOST") or "imap.exmail.qq.com",
        "port": int(cfg.get("IMAP_PORT") or 993),
        "user": cfg.get("IMAP_USER") or cfg.get("SMTP_USER"),
        "pass": cfg.get("IMAP_PASS") or cfg.get("SMTP_PASS"),
        "enabled": bool(cfg.get("IMAP_USER") or cfg.get("SMTP_USER")),
    }


def add_suppression(session, email_addr: str, reason: str):
    """加入抑制列表（幂等）。session 由调用方管理并 commit"""
    from app.models.models import SuppressionList
    email_addr = (email_addr or "").strip().lower()
    if not email_addr:
        return
    if not session.query(SuppressionList).filter(SuppressionList.email == email_addr).count():
        session.add(SuppressionList(email=email_addr[:200], reason=reason))


def _decode(s: str) -> str:
    out = ""
    for t, enc in decode_header(s or ""):
        out += t.decode(enc or "utf-8", "ignore") if isinstance(t, bytes) else t
    return out


def _body_text(msg) -> str:
    txt = ""
    for part in msg.walk():
        if part.get_content_type() in ("text/plain", "text/html") and not part.get_filename():
            payload = part.get_payload(decode=True)
            if payload:
                enc = part.get_content_charset() or "utf-8"
                txt += payload.decode(enc, "ignore")
    txt = re.sub(r"<style[\s\S]*?</style>|<script[\s\S]*?</script>|<[^>]+>", " ", txt)
    return re.sub(r"\s+", " ", txt).strip()[:2000]


def _draft_reply(name: str, subject: str, body: str, intent: str) -> str:
    """询盘回复草稿：按当前启用策略的卖点生成，人工审核后发送"""
    from app.db import Session
    from app.models.models import PromptTpl
    from app.services.enrich import _llm_json
    s = Session()
    tpl = s.query(PromptTpl).filter(PromptTpl.is_active == True).first()
    s.close()
    pts = (tpl.selling_points if tpl else "") or "稳定舱位、有竞争力运价、中欧班列与海外仓服务"
    r = _llm_json(f"客户来信。客户名:{name or '客户'} 主题:{subject}\n正文:{body[:1000]}\n客户意图:{intent}\n我方优势:{pts[:300]}\n"
                  f"写一封专业回复草稿（客户用英文则回英文，中文则回中文），100-200词，具体回应客户问题，结尾给出下一步（如报价需要的信息）。\n"
                  f"输出JSON：{{\"subject\":\"回复主题(带Re:前缀)\",\"body\":\"回复正文\"}}")
    return json.dumps(r, ensure_ascii=False)[:4000] if r else ""


def scan(on_progress=None) -> bool:
    """扫描收件箱。返回 False=已在运行。真实 IMAP 拉取+分类在后台线程执行"""
    with _reg:
        if _scan["running"]:
            return False
        _scan.update(running=True, msg="连接邮箱…", scanned=0, new=0)

    def _job():
        try:
            from app.db import Session
            from app.models.models import Lead, FollowUp, InboundMail, SysKv
            from app.services.enrich import _llm_json
            c = _cfg()
            if not c["enabled"] or not c["pass"]:
                _scan["msg"] = "未配置邮箱账号（IMAP 复用 SMTP 账号，请到发送配置里填写）"
                return
            s = Session()
            kv = s.get(SysKv, "last_imap_sync")
            since = (datetime.strptime(kv.value, "%Y-%m-%d").date() if kv and kv.value
                     else (datetime.now() - timedelta(days=7)).date())
            M = imaplib.IMAP4_SSL(c["host"], c["port"])
            M.login(c["user"], c["pass"])
            M.select("INBOX")
            _, data = M.search(None, "SINCE", since.strftime("%d-%b-%Y"))
            ids = data[0].split()
            _scan["msg"] = f"拉取到 {len(ids)} 封邮件，逐封分类…"
            for i, num in enumerate(ids):
                with _reg:
                    _scan.update(scanned=i + 1, msg=f"分类 {i+1}/{len(ids)}")
                try:
                    _, md = M.fetch(num, "(BODY.PEEK[])")
                    raw = md[0][1] if md and md[0] and md[0] != b")" else b""
                    if not raw:
                        continue
                    msg = email.message_from_bytes(raw)
                    mid = (msg.get("Message-ID") or "").strip()[:250]
                    frm_name, frm_addr = parseaddr(_decode(msg.get("From", "")))
                    frm_addr = (frm_addr or "").lower()
                    if not frm_addr or frm_addr.endswith(c["user"].lower()):   # 跳过自己发的
                        continue
                    s2 = Session()
                    if mid and s2.query(InboundMail).filter(InboundMail.msg_id == mid).count():
                        s2.close()
                        continue
                    s2.close()
                    subject = _decode(msg.get("Subject", ""))[:300]
                    body = _body_text(msg)
                    cls = _llm_json(
                        f"来信主题:{subject}\n来信人:{frm_addr}\n正文:{body[:1200]}\n"
                        f"判断分类：inquiry(询盘/业务意向/价格咨询)/unsubscribe(退订、拒绝、不要再发)/"
                        f"auto(系统自动回复如休假代理、已收到确认)/noise(广告、验证码、通知、无关)\n"
                        f"输出JSON：{{\"classification\":\"\",\"intent\":\"一句话摘要\",\"suggest\":\"给业务员的建议动作\"}}") or {}
                    kind = (cls.get("classification") or "noise").lower()
                    if kind not in ("inquiry", "unsubscribe", "auto", "noise"):
                        kind = "noise"
                    lead = s.query(Lead).filter(Lead.email == frm_addr).first()
                    im = InboundMail(msg_id=mid, from_email=frm_addr, from_name=(frm_name or "")[:100],
                                     subject=subject, snippet=body[:1500], classification=kind,
                                     intent=(cls.get("intent") or "")[:300],
                                     lead_id=lead.id if lead else None)
                    if kind == "inquiry":
                        im.draft_reply = _draft_reply(frm_name or frm_addr, subject, body, cls.get("intent", ""))
                        if lead:
                            lead.replied = 1
                            lead.status = "replied"
                            s.add(FollowUp(lead_id=lead.id, type="回复",
                                           content=f"来信「{subject}」· {(cls.get('intent') or '')[:150]}",
                                           next_action=(cls.get("suggest") or "")[:200]))
                    elif kind == "unsubscribe":
                        add_suppression(s, frm_addr, "unsubscribe")
                        if lead:
                            lead.status = "blacklist"
                        im.status = "done"
                    s.add(im)
                    s.commit()
                    with _reg:
                        _scan["new"] += 1
                    M.store(num, "+FLAGS", "\\Seen")
                except Exception:
                    continue
            try:
                M.logout()
            except Exception:
                pass
            s = Session()
            kv = s.get(SysKv, "last_imap_sync")
            if not kv:
                from app.models.models import SysKv as SK
                kv = SK(key="last_imap_sync")
                s.add(kv)
            kv.value = datetime.now().strftime("%Y-%m-%d")
            s.commit()
            s.close()
            _scan["msg"] = f"完成：扫描 {len(ids)} 封，新入库 {_scan['new']} 封"
        except Exception as e:
            _scan["msg"] = f"扫描失败：{str(e)[:150]}（腾讯企业邮需在后台开启 IMAP，账号密码同 SMTP）"
        finally:
            with _reg:
                _scan["running"] = False

    threading.Thread(target=_job, daemon=True).start()
    return True
