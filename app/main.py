from fastapi import FastAPI, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from app.db import Session, engine
from app.models.models import Lead, Copy, CollectTask, ChannelCfg, PromptTpl, SendLog
from app.models.models import Base as _Base
from app.seed import run
from datetime import datetime, timedelta
import os, time

app = FastAPI(title="外贸客户开发系统")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ---------- 后管登录鉴权 ----------
PUBLIC_PATHS = {"/api/login", "/api/health"}

@app.on_event("startup")
def _init_admin():
    from sqlalchemy import text as _text
    _Base.metadata.create_all(engine)   # 空库先建表（幂等），后续 ALTER 才有目标
    cols = {
        "leads": ["website VARCHAR(200) DEFAULT ''", "phone VARCHAR(100) DEFAULT ''", "address VARCHAR(200) DEFAULT ''",
                  "note VARCHAR(200) DEFAULT ''", "is_partner INT DEFAULT 0", "replied INT DEFAULT 0",
                  "email_valid VARCHAR(20) DEFAULT ''", "email_verified_at VARCHAR(30) DEFAULT ''", "send_count INT DEFAULT 0",
                  "email_source_url VARCHAR(300) DEFAULT ''", "email_evidence VARCHAR(500) DEFAULT ''", "enrich_trace TEXT NULL",
                  "pol VARCHAR(60) DEFAULT ''", "pod VARCHAR(60) DEFAULT ''", "lane VARCHAR(120) DEFAULT ''",
                  "commodity VARCHAR(100) DEFAULT ''", "volume VARCHAR(60) DEFAULT ''", "last_ship_at VARCHAR(30) DEFAULT ''"],
        "prompt_templates": ["scene VARCHAR(50) DEFAULT '通用触达'", "is_active INT DEFAULT 0",
                             "cta_exit_url VARCHAR(200) DEFAULT ''", "cta_import_url VARCHAR(200) DEFAULT ''", "track_base VARCHAR(200) DEFAULT ''"],
    }
    with engine.connect() as _conn:
        for t, cs in cols.items():
            for c in cs:
                try: _conn.execute(_text(f"ALTER TABLE {t} ADD COLUMN {c}"))
                except Exception: pass
    try:
        with engine.connect() as conn:
            conn.execute(_text("UPDATE prompt_templates SET is_active=1 WHERE id=(SELECT id FROM (SELECT id FROM prompt_templates ORDER BY id LIMIT 1) x)"))
            conn.commit()
    except Exception: pass
    from app.services.auth import ensure_default_admin
    ensure_default_admin()
    _ensure_channels()
    from app.services.autopilot import start_scheduler
    start_scheduler()   # 常驻调度：每日流水线 + IMAP 定期扫描（配置见 /api/autopilot）

def _ensure_channels():
    """渠道配置补齐：seed 只在空库时跑，线上新渠道在此确保存在（幂等）"""
    from sqlalchemy import text as _text
    defaults = {
        "搜索发现": {"fetcher": "http", "parser": "rules", "interval": 0, "daily_cap": 100},
        "货运展会": {"fetcher": "http", "parser": "rules", "interval": 30, "daily_cap": 200},
        "货运全球网": {"fetcher": "playwright", "parser": "hybrid", "interval": 30, "daily_cap": 200},
        "提单数据": {"fetcher": "api", "parser": "api", "interval": 0, "daily_cap": 100},
    }
    with engine.connect() as conn:
        for name, d in defaults.items():
            try:
                conn.execute(_text("INSERT INTO channel_cfg (name, fetcher, parser, interval, daily_cap, enabled, breaker, today_count) "
                                   "SELECT :name, :fetcher, :parser, :interval, :daily_cap, 1, 0, 0 FROM DUAL "
                                   "WHERE NOT EXISTS (SELECT id FROM channel_cfg WHERE name = :name)"),
                             {"name": name, "fetcher": d["fetcher"], "parser": d["parser"],
                              "interval": d["interval"], "daily_cap": d["daily_cap"]})
                conn.commit()
            except Exception:
                try: conn.rollback()
                except Exception: pass

@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/track/"):
        pass   # 追踪埋点必须公开（客户邮件客户端访问）
    elif path.startswith("/api") and path not in PUBLIC_PATHS:
        from app.services.auth import parse_token
        token = request.headers.get("Authorization", "").replace("Bearer ", "")
        if not token or not parse_token(token):
            return JSONResponse({"detail": "未登录或登录已过期"}, status_code=401)
    return await call_next(request)

from pydantic import BaseModel as _BM2
class LoginReq(_BM2):
    username: str
    password: str

@app.post("/api/login")
def login(req: LoginReq):
    from app.services.auth import verify_user, make_token
    if verify_user(req.username, req.password):
        return {"ok": True, "token": make_token(req.username), "username": req.username}
    return JSONResponse({"detail": "用户名或密码错误"}, status_code=401)

@app.post("/api/change-password")
def change_pw(req: dict):
    from app.services.auth import change_password
    token = None
    ok = change_password(req.get("username", ""), req.get("old", ""), req.get("new", ""))
    return {"ok": ok, "msg": "密码已修改" if ok else "旧密码错误"}

@app.get("/api/health")
def health():
    return {"ok": True}

@app.on_event("startup")
def _seed():
    run()
    get_tpl()          # 预置默认提示词模板
    from app.db import Session as S3
    from app.models.models import ChannelCfg as C
    s3 = S3()
    if not s3.query(C).filter(C.name == "货运展会").count():
        s3.add(C(name="货运展会", fetcher="http", parser="hybrid", interval=20, daily_cap=500, today_count=0))
    tj = s3.query(C).filter(C.name == "探迹").first()
    if tj: tj.enabled = False    # 按用户决策暂停探迹渠道
    s3.commit(); s3.close()

# ---------- Leads ----------
@app.get("/api/leads")
def list_leads(q: str = "", industry: str = "", province: str = "", source: str = "", status: str = "", has_email: int = 0, partner: int = -1, replied: int = -1, hide_invalid: int = 1,
               lane_q: str = "", pod: str = "", commodity: str = "", page: int = 1, size: int = 10):
    from sqlalchemy import or_ as _or
    s = Session()
    query = s.query(Lead)
    if q: query = query.filter(Lead.company.contains(q) | Lead.contact.contains(q))
    if industry: query = query.filter(Lead.industry == industry)
    if province: query = query.filter(Lead.province == province)
    if source: query = query.filter(Lead.source == source)
    if status: query = query.filter(Lead.status == status)
    if has_email: query = query.filter(Lead.email != "")
    if partner == 1: query = query.filter(Lead.is_partner == 1)
    elif partner == 0: query = query.filter(Lead.is_partner == 0)
    if replied == 1: query = query.filter(_or(Lead.replied == 1, Lead.status == "replied"))
    elif replied == 0: query = query.filter(_or(Lead.replied == 0, Lead.replied.is_(None)))
    if hide_invalid: query = query.filter(_or(Lead.email_valid.is_(None), Lead.email_valid != "invalid", Lead.email == ""))
    # 航线狙击：一框模糊命中 航线/起运港/目的港/商品
    if lane_q:
        kw = lane_q.strip()
        query = query.filter(_or(Lead.lane.contains(kw), Lead.pol.contains(kw), Lead.pod.contains(kw), Lead.commodity.contains(kw)))
    if pod: query = query.filter(Lead.pod.contains(pod.strip()))
    if commodity: query = query.filter(Lead.commodity.contains(commodity.strip()))
    total = query.count()
    rows = query.order_by(Lead.last_ship_at.desc(), Lead.id.desc()).offset((page-1)*size).limit(size).all()
    s.close()
    return {"total": total, "items": [{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in rows]}

@app.post("/api/leads/{lead_id}/blacklist")
def blacklist(lead_id: int):
    s = Session(); r = s.get(Lead, lead_id)
    if r: r.status = "blacklist"
    s.commit(); s.close()
    return {"ok": True}

class GenReq(BaseModel):
    lead_ids: list[int]

@app.post("/api/copies/generate")
def generate(req: GenReq):
    """演示模式：直接产出占位文案；接入 DeepSeek Key 后走 services/copy_service"""
    s = Session(); n = 0
    for lid in req.lead_ids:
        lead = s.get(Lead, lid)
        if not lead or lead.status == "blacklist": continue
        s.add(Copy(lead_id=lead.id,
                   subject=f"Sea freight partner for {lead.province} {lead.industry} exporters",
                   body=f"Dear {lead.contact},\n\nNoticed {lead.company} exports {lead.industry} products from {lead.province}. We can offer stable space and competitive rates from Shanghai.\n\nIf you prefer not to receive such emails, reply with UNSUBSCRIBE.\n\nBest regards,\n上海润衡国际物流",
                   status="pending"))
        lead.status = "copying"; n += 1
    s.commit(); s.close()
    return {"ok": True, "generated": n}

@app.get("/api/copies")
def list_copies(status: str = "", page: int = 1, size: int = 10):
    s = Session()
    query = s.query(Copy)
    if status: query = query.filter(Copy.status == status)
    total = query.count()
    rows = query.order_by(Copy.id.desc()).offset((page-1)*size).limit(size).all()
    leads = {l.id: l for l in s.query(Lead).all()}
    s.close()
    items = []
    for r in rows:
        l = leads.get(r.lead_id)
        if not l: continue   # 孤儿文案（线索已被清理）不展示
        d = {c.name: getattr(r, c.name) for c in r.__table__.columns}
        d["company"] = l.company
        d["contact"] = l.contact
        d["email"] = l.email
        items.append(d)
    return {"total": len(items), "items": items}

@app.post("/api/copies/{cid}/confirm")
def confirm(cid: int):
    s = Session(); r = s.get(Copy, cid)
    if r:
        r.status = "confirmed"
        lead = s.get(Lead, r.lead_id)
        if lead: lead.status = "ready"
    s.commit(); s.close(); return {"ok": True}

@app.post("/api/copies/{cid}/reject")
def reject(cid: int):
    s = Session(); r = s.get(Copy, cid)
    if r: r.status = "rejected"
    s.commit(); s.close(); return {"ok": True}

@app.put("/api/copies/{cid}")
def update_copy(cid: int, req: dict):
    """保存人工润色后的主题/正文（确认发送前调用，确保发出的是编辑后版本）"""
    s = Session(); r = s.get(Copy, cid)
    if not r:
        s.close(); return {"ok": False, "msg": "文案不存在"}
    if "subject" in req: r.subject = (req.get("subject") or "").strip()[:200]
    if "body" in req: r.body = req.get("body") or ""
    s.commit(); s.close()
    return {"ok": True, "msg": "已保存修改"}

# ---------- Tasks ----------
@app.get("/api/tasks")
def list_tasks(page: int = 1, size: int = 10):
    s = Session()
    total = s.query(CollectTask).count()
    rows = s.query(CollectTask).order_by(CollectTask.id.desc()).offset((page-1)*size).limit(size).all()
    s.close()
    return {"total": total, "items": [{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in rows]}

class TaskReq(BaseModel):
    channel: str
    keyword: str

@app.post("/api/tasks")
def create_task(req: TaskReq):
    """演示模式：模拟创建并立即返回完成结果；真实模式接 collectors/ 适配器"""
    s = Session()
    t = CollectTask(channel=req.channel, keyword=req.keyword, status="done", new_leads=0, msg="演示模式：任务已登记，真实采集待接入 collectors 适配器")
    s.add(t); s.commit()
    data = {c.name: getattr(t, c.name) for c in t.__table__.columns}
    s.close()
    return {"ok": True, "task": data}

# ---------- Channels ----------
@app.get("/api/channels")
def list_channels():
    s = Session()
    rows = s.query(ChannelCfg).all()
    s.close()
    return {"items": [{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in rows]}

@app.post("/api/channels/{name}/toggle")
def toggle(name: str):
    s = Session(); r = s.query(ChannelCfg).filter(ChannelCfg.name == name).first()
    if r: r.enabled = not r.enabled
    s.commit(); s.close(); return {"ok": True}

@app.post("/api/channels/{name}/reset-breaker")
def reset_breaker(name: str):
    s = Session(); r = s.query(ChannelCfg).filter(ChannelCfg.name == name).first()
    if r: r.breaker = False
    s.commit(); s.close(); return {"ok": True}

# ---------- 航线狙击（提单客户 × 货运全球网询盘） ----------
import threading as _thl
from app.models.models import LaneIntel as _LaneIntel
_gla_lock = _thl.Lock()
@app.get("/api/lanes/summary")
def lanes_summary():
    """按航线聚合线索：起运×目的分组，含邮箱覆盖/已合作/主营商品（Python 侧聚合，兼容 MySQL 5.6）"""
    s = Session()
    groups = {}
    for l in s.query(Lead).filter(Lead.lane != "").all():
        key = l.lane.strip()[:120]
        g = groups.setdefault(key, {"lane": key, "leads": 0, "with_email": 0, "partners": 0,
                                    "commodities": {}, "last_ship_at": ""})
        g["leads"] += 1
        if l.email: g["with_email"] += 1
        if l.is_partner: g["partners"] += 1
        if l.commodity:
            c = l.commodity.strip()[:20]
            g["commodities"][c] = g["commodities"].get(c, 0) + 1
        if l.last_ship_at and l.last_ship_at > g["last_ship_at"]:
            g["last_ship_at"] = l.last_ship_at
    items = []
    for g in groups.values():
        top = sorted(g["commodities"].items(), key=lambda x: -x[1])[:3]
        items.append({"lane": g["lane"], "leads": g["leads"], "with_email": g["with_email"],
                      "partners": g["partners"],
                      "top_commodities": "、".join(f"{k}×{v}" for k, v in top),
                      "last_ship_at": g["last_ship_at"]})
    items.sort(key=lambda x: (-x["leads"], x["lane"]))
    intel_n = s.query(_LaneIntel).count()
    intel_cn = s.query(_LaneIntel).filter(_LaneIntel.is_china_origin == 1).count()
    s.close()
    return {"items": items[:100], "lanes_total": len(items), "intel_total": intel_n, "intel_china": intel_cn}

@app.get("/api/lanes/intel")
def lanes_intel(q: str = "", china_only: int = 0, page: int = 1, size: int = 15):
    """货运全球网询盘情报流：按航线/港口/商品关键词过滤"""
    from sqlalchemy import or_ as _or3
    s = Session()
    query = s.query(_LaneIntel)
    if q:
        kw = q.strip()
        query = query.filter(_or3(_LaneIntel.lane.contains(kw), _LaneIntel.pol_port.contains(kw),
                                  _LaneIntel.pod_port.contains(kw), _LaneIntel.commodity.contains(kw),
                                  _LaneIntel.hs_code.contains(kw)))
    if china_only: query = query.filter(_LaneIntel.is_china_origin == 1)
    total = query.count()
    rows = query.order_by(_LaneIntel.id.desc()).offset((page-1)*size).limit(size).all()
    s.close()
    return {"total": total, "items": [{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in rows]}

_bol_lock = _thl.Lock()

@app.post("/api/lanes/bol/sync")
def lanes_bol_sync(req: dict):
    """提单数据同步：billofladingdata US AMS 提单 → 中国出口商航线画像 → leads
    req: {hs_codes: "940360,8429", date_from: "", date_to: "", max_records: 20}"""
    if _bol_lock.locked():
        return {"ok": False, "msg": "提单同步进行中，请稍后再试"}
    hs = [h.strip() for h in str(req.get("hs_codes") or "").replace("；", ",").replace("，", ",").split(",") if h.strip()]
    if not hs:
        return {"ok": False, "msg": "请输入 HS 编码（如 940360 家具、8528 电视，支持多个逗号分隔）"}
    try:
        max_records = max(5, min(int(req.get("max_records") or 20), 100))
    except Exception:
        max_records = 20
    args = {"hs_codes": hs, "date_from": str(req.get("date_from") or "")[:10],
            "date_to": str(req.get("date_to") or "")[:10], "max_records": max_records}
    kw = "提单 " + "/".join(hs)
    def _job():
        from app.db import Session as _S
        from app.models.models import CollectTask, ChannelCfg
        from app.collectors import bol_us
        from app.services.ingest import ingest as _ing
        with _bol_lock:
            s = _S(); t = CollectTask(channel="提单数据", keyword=kw, status="running", msg="启动中")
            s.add(t); s.commit(); tid = t.id; s.close()
            def prog(msg):
                s2 = _S(); r2 = s2.get(CollectTask, tid)
                if r2: r2.msg = msg; s2.commit()
                s2.close()
            try:
                rows, meta = bol_us.harvest(on_progress=prog, **args)
                added, dup, new_ids, merged = _ing(rows, "提单数据")
                s = _S(); r = s.get(CollectTask, tid)
                r.status, r.new_leads = "done", added
                r.msg = (f"提单 {meta['fetched']} 条：入库 {added} · 航线画像合并 {merged} · 同行过滤 {meta['skipped_peer']} · "
                         f"耗约 {meta['credits_est']} credits → 去航线狙击页看分布")
                ch = s.query(ChannelCfg).filter(ChannelCfg.name == "提单数据").first()
                if ch: ch.today_count += added
                s.commit(); s.close()
            except Exception as e:
                s = _S(); r = s.get(CollectTask, tid)
                r.status, r.msg = "failed", str(e)[:300]
                s.commit(); s.close()
    _thl.Thread(target=_job, daemon=True).start()
    return {"ok": True, "msg": f"提单同步已启动（HS {'/'.join(hs)}，预算≈{max_records*2} credits），进度见「采集任务」"}

@app.post("/api/lanes/intel/sync")
def lanes_intel_sync(max_pages: int = 1):
    """同步货运全球网最新询盘到航线情报池（后台执行，进度看采集任务）"""
    if _gla_lock.locked():
        return {"ok": False, "msg": "询盘同步进行中，请稍后再试"}
    def _job():
        from app.collectors import gla
        from app.db import Session as _S
        from app.models.models import CollectTask
        with _gla_lock:
            s = _S(); t = CollectTask(channel="货运全球网", keyword="询盘同步", status="running", msg="启动中")
            s.add(t); s.commit(); tid = t.id; s.close()
            def prog(msg):
                s2 = _S(); r2 = s2.get(CollectTask, tid)
                if r2: r2.msg = msg; s2.commit()
                s2.close()
            try:
                cards, lead_rows = gla.harvest(max_pages=max_pages, on_progress=prog)
                new = gla.save_intel(cards)
                added = 0
                if lead_rows:
                    from app.services.ingest import ingest as _ing2
                    added, _d, _i, _m = _ing2(lead_rows, "货运全球网")
                prog(f"[完成] 询盘 {len(cards)} 条 → 新情报 {new} 条（去重 {len(cards)-new}），转线索 {added} 条")
                s = _S(); r = s.get(CollectTask, tid)
                r.status, r.new_leads, r.msg = "done", new, f"询盘 {len(cards)} 条，新情报 {new} 条，中国起运 {sum(1 for c in cards if c['is_china_origin'])} 条"
                ch = s.query(ChannelCfg).filter(ChannelCfg.name == "货运全球网").first()
                if ch: ch.today_count += new
                s.commit(); s.close()
            except Exception as e:
                s = _S(); r = s.get(CollectTask, tid)
                r.status, r.msg = "failed", f"异常: {str(e)[:300]}"
                s.commit(); s.close()
    _thl.Thread(target=_job, daemon=True).start()
    return {"ok": True, "msg": "询盘同步已启动（约需 30 秒），进度见「采集任务」"}

# ---------- Dashboard ----------
@app.get("/api/dashboard")
def dashboard():
    s = Session()
    today = datetime.now().strftime("%Y-%m-%d")
    d = {
        "leads_total": s.query(Lead).count(),
        "leads_ready": s.query(Lead).filter(Lead.status == "ready").count(),
        "copies_pending": s.query(Copy).filter(Copy.status == "pending").count(),
        "breaker_channels": s.query(ChannelCfg).filter(ChannelCfg.breaker == True).count(),
        "today_new": s.query(Lead).filter(Lead.created_at.like(f"{today}%")).count(),
        "sources": [],
    }
    for (src, cnt) in s.query(Lead.source, func_count()).group_by(Lead.source).all():
        d["sources"].append({"source": src, "count": cnt})
    s.close()
    return d

def func_count():
    from sqlalchemy import func
    return func.count(Lead.id)

# ---------- Frontend static（SPA兜底必须在文件最末尾注册，且放行 /api） ----------
web_dist = os.path.join(os.path.dirname(__file__), "..", "web", "dist")
if os.path.isdir(web_dist):
    app.mount("/assets", StaticFiles(directory=os.path.join(web_dist, "assets")), name="assets")

def _spa(path: str):
    if path.startswith("api/") or path == "api":
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail": "not found"}, status_code=404)
    f = os.path.join(web_dist, path)
    if os.path.isfile(f): return FileResponse(f)
    return FileResponse(os.path.join(web_dist, "index.html"))

m = None  # 占位，文件末尾统一注册

# ---------- Stats (Dashboard charts，全部真实数据) ----------
from sqlalchemy import func as _fn, or_ as _or2, case as _case
from app.models.models import Lead as _L

@app.get("/api/stats")
def stats():
    s = Session()
    by_status = {k: 0 for k in ["new", "copying", "ready", "replied", "blacklist"]}
    for k, v in s.query(_L.status, _fn.count(_L.id)).group_by(_L.status).all():
        by_status[k] = v
    now = datetime.now()
    # 近30天真实新增趋势（按入库日期分组）
    rows = s.query(_fn.date(_L.created_at), _fn.count(_L.id)).filter(
        _L.created_at >= now - timedelta(days=29)).group_by(_fn.date(_L.created_at)).all()
    dmap = {str(d): c for d, c in rows}
    trend = [{"date": (now - timedelta(days=i)).strftime("%m-%d"),
              "count": dmap.get((now - timedelta(days=i)).strftime("%Y-%m-%d"), 0)} for i in range(29, -1, -1)]
    total = sum(by_status.values())
    with_email = s.query(_fn.count(_L.id)).filter(_L.email != "").scalar()
    valid = s.query(_fn.count(_L.id)).filter(_L.email_valid.in_(("valid", "catchall"))).scalar()
    new_7d = s.query(_fn.count(_L.id)).filter(_L.created_at >= now - timedelta(days=7)).scalar()
    prev_7d = s.query(_fn.count(_L.id)).filter(_L.created_at >= now - timedelta(days=14),
                                               _L.created_at < now - timedelta(days=7)).scalar()
    up_7d = round((new_7d - prev_7d) * 100 / prev_7d) if prev_7d else (100 if new_7d else 0)
    dup_companies = total - s.query(_fn.count(_fn.distinct(_L.company))).scalar()
    # 渠道今日真实进度（channel_cfg）
    chs = []
    for c in s.query(ChannelCfg).all():
        state = "breaker" if c.breaker else ("running" if c.enabled else "idle")
        chs.append({"name": c.name, "count": c.today_count or 0, "cap": c.daily_cap or 100, "state": state})
    s.close()
    return {
        "by_status": by_status,
        "trend": trend,
        "email_valid_rate": round(valid * 100 / with_email, 1) if with_email else 0,
        "dedup_rate": round(dup_companies * 100 / total, 1) if total else 0,
        "kpi": {"leads_total": total, "today_new": trend[-1]["count"], "new_7d": new_7d, "up_7d": up_7d,
                "copies_pending": by_status.get("copying", 0), "ready": by_status.get("ready", 0)},
        "today_channels": chs,
    }

@app.get("/api/funnel-sankey")
def funnel_sankey():
    """线索转化链路桑基图：来源 → 入库 → 有邮箱 → 校验通过 → 可发信 → 已回复（真实数据）"""
    s = Session()
    STAGES = ["入库", "有邮箱", "校验通过", "可发信", "已回复"]
    agg = {}
    q = (s.query(_L.source, _fn.count(_L.id),
                 _fn.sum(_case((_L.email != "", 1), else_=0)),
                 _fn.sum(_case((_L.email_valid.in_(("valid", "catchall")), 1), else_=0)),
                 _fn.sum(_case((_L.status.in_(("ready", "replied")) | (_L.replied == 1), 1), else_=0)),
                 _fn.sum(_case((_L.replied == 1, 1), else_=0)))
         .group_by(_L.source).all())
    s.close()
    for src, total, with_email, valid, ready, replied in q:
        agg[src or "未知来源"] = (int(total or 0), int(with_email or 0), int(valid or 0), int(ready or 0), int(replied or 0))
    nodes, links = [], []
    seen = set()
    def add(n):
        if n not in seen:
            seen.add(n); nodes.append({"name": n})
    for st_ in STAGES: add(st_)
    sum_email = sum(v[1] for v in agg.values())
    sum_valid = sum(v[2] for v in agg.values())
    sum_ready = sum(v[3] for v in agg.values())
    sum_reply = sum(v[4] for v in agg.values())
    for src, (total, with_email, valid, ready, replied) in agg.items():
        add(src)
        links.append({"source": src, "target": "入库", "value": total})
    flows = [("入库", "有邮箱", sum_email), ("有邮箱", "校验通过", sum_valid),
             ("校验通过", "可发信", sum_ready), ("可发信", "已回复", sum_reply)]
    for a, b, v in flows:
        if v > 0: links.append({"source": a, "target": b, "value": v})
    return {"nodes": nodes, "links": links}

@app.get("/api/channel-radar")
def channel_radar():
    """渠道健康度雷达：线索量 / 邮箱获取率 / 邮箱有效率 / 可发信率 / 回复率（相对归一化）"""
    s = Session()
    q = (s.query(_L.source, _fn.count(_L.id),
                 _fn.sum(_case((_L.email != "", 1), else_=0)),
                 _fn.sum(_case((_L.email_valid.in_(("valid", "catchall")), 1), else_=0)),
                 _fn.sum(_case((_L.status.in_(("ready", "replied")) | (_L.replied == 1), 1), else_=0)),
                 _fn.sum(_case((_L.replied == 1, 1), else_=0)))
         .group_by(_L.source).all())
    s.close()
    data = []
    for src, total, with_email, valid, ready, replied in q:
        total = total or 1
        data.append({"name": src or "未知来源", "total": total,
                     "email_rate": (with_email or 0) / total * 100,
                     "valid_rate": (valid or 0) / total * 100,
                     "ready_rate": (ready or 0) / total * 100,
                     "reply_rate": (replied or 0) / total * 100})
    data.sort(key=lambda x: -x["total"])
    data = data[:5]
    max_total = max((d["total"] for d in data), default=1)
    indicators = [{"name": "线索量", "max": 100}, {"name": "邮箱获取率", "max": 100},
                  {"name": "邮箱有效率", "max": 100}, {"name": "可发信率", "max": 100}, {"name": "回复率", "max": 100}]
    series = [{"name": d["name"],
               "value": [round(d["total"] * 100 / max_total, 1), round(d["email_rate"], 1),
                         round(d["valid_rate"], 1), round(d["ready_rate"], 1), round(d["reply_rate"], 1)]}
              for d in data]
    return {"indicators": indicators, "series": series}
# ---------- Channel auth sessions ----------
from app.services import session_service as _ss

@app.get("/api/channels/{name}/auth-status")
def auth_status_ep(name: str):
    return _ss.auth_status(name)

@app.post("/api/channels/{name}/authorize")
def authorize_ep(name: str):
    """有头浏览器弹出，用户手动登录；因接口会阻塞5分钟，真实环境应由前端轮询 auth-status"""
    import threading
    def _go(): _ss.authorize(name)
    threading.Thread(target=_go, daemon=True).start()
    return {"ok": True, "msg": "浏览器窗口已弹出，请在窗口中完成登录，系统检测到登录成功后自动保存会话"}

# ---------- Real collection ----------
import re, threading as _th
_collect_lock = _th.Lock()

@app.post("/api/tasks/{channel}/run")
def run_channel(channel: str, keyword: str = "", max_cards: int = 10, industry: str = "", province: str = ""):
    """真实采集入口：探迹/货运全球网（Playwright）。频率纪律由 collectors 内部强制。"""
    if channel not in ("探迹", "货运展会", "搜索发现", "货运全球网"):
        return {"ok": False, "msg": f"{channel} 适配器尚未接入，当前可用：探迹、货运展会、搜索发现、货运全球网"}
    if channel == "货运全球网":
        return lanes_intel_sync(max_pages=1)
    if _collect_lock.locked():
        return {"ok": False, "msg": "已有采集任务在执行中，请稍后再试"}
    def _job():
        from app.collectors import tungee
        from app.services.ingest import ingest
        from app.db import Session
        from app.models.models import CollectTask, ChannelCfg
        with _collect_lock:
            s = Session()
            t = CollectTask(channel=channel, keyword=keyword, status="running", msg="启动中")
            s.add(t); s.commit(); tid = t.id; s.close()
            def prog(msg):
                s2 = Session(); r2 = s2.get(CollectTask, tid)
                if r2: r2.msg = msg; s2.commit()
                s2.close()
            try:
                if channel == "货运展会":
                    from app.collectors import expo
                    rows = expo.harvest(on_progress=prog)
                elif channel == "搜索发现":
                    from app.collectors import discover
                    rows = discover.discover(industry, province, on_progress=prog)
                else:
                    rows = tungee.collect(keyword, max_cards=max_cards, on_progress=prog, headless=False)
                added, dup, new_ids, merged = ingest(rows, channel)
                s = Session(); r = s.get(CollectTask, tid)
                r.status, r.new_leads = "done", added
                r.msg = f"入库 {added} 条（去重 {dup}）→ 自动深挖+校验中…"
                ch = s.query(ChannelCfg).filter(ChannelCfg.name == channel).first()
                if ch: ch.today_count += added
                s.commit(); s.close()
                # ── 自动串联：Agent深挖 → 邮箱校验（一步到位，含证据链落库）──
                from app.services.enrich import enrich_agent
                from app.services.batch_worker import _apply_enrich
                AUTO_N = min(len(new_ids), 15)
                got_email = 0
                for j, lid in enumerate(new_ids[:AUTO_N]):
                    prog(f"[自动深挖 {j+1}/{AUTO_N}] 处理中…")
                    try:
                        s = Session(); l = s.get(Lead, lid); company = l.company; s.close()
                        r2 = enrich_agent(company)
                        if _apply_enrich(lid, r2):
                            got_email += 1
                    except Exception:
                        pass
                    time.sleep(20)   # 频率纪律：深挖间隔≥20s
                s = Session(); r = s.get(CollectTask, tid)
                r.msg = (f"完成：入库 {added} 条 → 自动深挖 {AUTO_N} 条，{got_email} 条获得有效邮箱进入可触达状态；"
                         f"其余待深挖（可在线索池点「Agent批量深挖」补全）")
                s.commit(); s.close()
            except Exception as e:
                s = Session(); r = s.get(CollectTask, tid)
                r.status, r.msg = "failed", f"异常: {str(e)[:300]}"
                s.commit(); s.close()
    _th.Thread(target=_job, daemon=True).start()
    return {"ok": True, "msg": "真实采集任务已启动（有头浏览器，请勿关闭弹出的窗口）"}

# ---------- 企业深挖（单家，证据链） ----------
from app.services.batch_worker import status as _bw_status, start_enrich, start_verify, start_cleanup

@app.get("/api/enrich")
def enrich_ep(company: str = ""):
    """单家深挖：返回官网/邮箱（含来源页+原文片段）/电话/地址/Agent轨迹"""
    company = (company or "").strip()[:80]
    if not company:
        return {"msg": "请输入公司名"}
    from app.services.enrich import enrich_agent
    r = enrich_agent(company)
    r.setdefault("source_urls", [])
    r.setdefault("emails", []); r.setdefault("phones", [])
    return r

# ---------- 批量任务（深挖/校验/清理，单飞限速） ----------
@app.post("/api/enrich-batch")
def enrich_batch_ep(limit: int = 10):
    ok, msg = start_enrich(limit)
    if not ok: return {"ok": False, "msg": msg}
    return {"ok": True, "msg": f"批量深挖已启动：高评分缺邮箱线索优先，每条间隔≥15s（本批最多{min(limit,500)}条）"}

@app.get("/api/enrich-batch/status")
def enrich_batch_status():
    return {"ok": True, **_bw_status("enrich")}

@app.post("/api/verify-batch")
def verify_batch_ep(limit: int = 20):
    ok, msg = start_verify(limit)
    if not ok: return {"ok": False, "msg": msg}
    return {"ok": True, "msg": f"批量校验已启动（本批最多{min(limit,500)}条，SMTP握手逐条判定）"}

@app.post("/api/cleanup-no-email")
def cleanup_ep(limit: int = 100):
    ok, msg = start_cleanup(limit)
    if not ok: return {"ok": False, "msg": msg}
    return {"ok": True, "msg": f"清理已启动：缺邮箱线索先补挖一轮、仍无邮箱则删除（本批最多{min(limit,500)}条，限速运行）"}

@app.get("/api/cleanup/status")
def cleanup_status():
    s = Session()
    from sqlalchemy import or_ as _o3
    no_email = s.query(Lead).filter(Lead.is_partner == 0, Lead.status != "blacklist",
                                    _o3(Lead.email == "", Lead.email.is_(None))).count()
    s.close()
    return {"ok": True, "no_email": no_email, **_bw_status("cleanup")}

# ---------- AI 拓客（一句话目标 → LLM解析 → 搜索发现 → 深挖校验串联） ----------
_smart = {"running": False, "log": [], "result": None}
_smart_lock = _th.Lock()

@app.post("/api/smart-search")
def smart_search(req: dict):
    goal = (req.get("goal") or "").strip()[:200]
    if not goal:
        return {"ok": False, "msg": "请描述你的拓客目标"}
    if not _smart_lock.acquire(blocking=False):
        return {"ok": False, "msg": "已有 AI 拓客任务在执行，请等它完成"}
    _smart.update(running=True, log=[f"🎯 目标：{goal}"], result=None)
    def _job():
        try:
            from app.services.enrich import _llm_json, enrich_agent
            from app.collectors import discover as _disc
            from app.services.ingest import ingest
            def log(m):
                _smart["log"].append(str(m)[:160])
            r = _llm_json(f'用户的外贸拓客目标："{goal}"\n解析出行业（中文短词）与地区（中国城市名，未指明则"苏州"）。输出JSON：{{"industry":"","province":""}}')
            industry = ((r or {}).get("industry") or "机械设备").strip()[:20]
            province = ((r or {}).get("province") or "苏州").strip()[:20]
            log(f"🧠 解析目标 → 行业[{industry}] · 地区[{province}]")
            rows = _disc.discover(industry, province, on_progress=log)
            if not rows:
                log("❌ 本轮未发现候选企业，换个目标描述或到「API配置」检查 Serper Key")
                _smart.update(running=False, result={"found": 0, "emailed": 0})
                return
            added, dup, new_ids, _merged = ingest(rows, "AI拓客")
            log(f"✅ 入库 {added} 条（去重 {dup}）→ 开始逐家深挖校验…")
            emailed = 0
            N = min(len(new_ids), 10)
            for j, lid in enumerate(new_ids[:N]):
                s = Session(); l = s.get(Lead, lid); company = l.company if l else ""; s.close()
                log(f"[深挖 {j+1}/{N}] {company}")
                try:
                    r2 = enrich_agent(company)
                    if _apply_enrich_main(lid, r2):
                        emailed += 1
                        log(f"  ✅ {company} 获得有效邮箱，已入可触达池")
                    else:
                        log(f"  ➖ {company} 本轮无可触达邮箱（宁缺毋滥）")
                except Exception as e:
                    log(f"  ⚠️ {company} 深挖异常：{str(e)[:60]}")
                time.sleep(15)   # 频率纪律
            log(f"🏁 完成：发现 {len(rows)} 家 · 入库 {added} · {emailed} 家可触达")
            _smart.update(running=False, result={"found": len(rows), "emailed": emailed})
        except Exception as e:
            _smart["log"].append(f"❌ 异常：{str(e)[:150]}")
            _smart.update(running=False, result={"found": 0, "emailed": 0})
        finally:
            _smart_lock.release()
    _th.Thread(target=_job, daemon=True).start()
    return {"ok": True, "msg": "AI 拓客已启动"}

def _apply_enrich_main(lead_id, r):
    from app.services.batch_worker import _apply_enrich
    return _apply_enrich(lead_id, r)

@app.get("/api/smart-search/status")
def smart_search_status():
    return {"running": _smart["running"], "log": _smart["log"][-80:], "result": _smart["result"]}

# ---------- 回信工作台（IMAP 收信 → LLM 分类 → 草稿/自动动作） ----------
from app.services import inbound as _inbound
from app.services import autopilot as _ap

@app.get("/api/inbox")
def inbox_list(status: str = "", classification: str = "", page: int = 1, size: int = 20):
    from app.models.models import InboundMail
    s = Session()
    q = s.query(InboundMail)
    if status: q = q.filter(InboundMail.status == status)
    if classification: q = q.filter(InboundMail.classification == classification)
    total = q.count()
    rows = q.order_by(InboundMail.id.desc()).offset((page - 1) * size).limit(size).all()
    lead_ids = {r.lead_id for r in rows if r.lead_id}
    leads = {l.id: l for l in s.query(Lead).filter(Lead.id.in_(lead_ids)).all()} if lead_ids else {}
    s.close()
    items = [{**{c.name: getattr(r, c.name) for c in r.__table__.columns},
              "company": leads[r.lead_id].company if r.lead_id in leads else ""} for r in rows]
    return {"total": total, "items": items}

@app.get("/api/inbox/scan-status")
def inbox_scan_status():
    return {"ok": True, **_inbound.status()}

@app.post("/api/inbox/scan")
def inbox_scan_ep():
    if not _inbound.scan():
        return {"ok": False, "msg": _inbound.status()["msg"] or "扫描已在运行中"}
    return {"ok": True, "msg": "收件箱扫描已启动（拉取近7天新邮件并分类）"}

@app.post("/api/inbox/{mid}/reply")
def inbox_reply(mid: int, req: dict):
    """发送回复草稿（人工审核后的动作）"""
    import smtplib, json as _j, os as _os
    from email.mime.text import MIMEText
    from email.header import Header
    content = (req.get("content") or "").strip()
    subject = (req.get("subject") or "").strip()
    if not content:
        return {"ok": False, "msg": "回复内容为空"}
    from app.models.models import InboundMail, FollowUp
    s = Session()
    im = s.get(InboundMail, mid)
    if not im:
        s.close(); return {"ok": False, "msg": "邮件不存在"}
    to = im.from_email
    s.close()
    cfg = _j.load(open(_os.path.join(_os.path.dirname(__file__), "..", "config", ".env.json")))
    try:
        port = int(cfg.get("SMTP_PORT") or 465)
        srv = smtplib.SMTP_SSL(cfg["SMTP_HOST"], port, timeout=20) if port == 465 else smtplib.SMTP(cfg["SMTP_HOST"], port, timeout=20)
        if port != 465: srv.starttls()
        srv.login(cfg["SMTP_USER"], cfg["SMTP_PASS"])
        msg = MIMEText(content, "plain", "utf-8")
        msg["Subject"] = Header(subject or "Re: 回复", "utf-8")
        msg["From"] = cfg["SMTP_FROM"]
        msg["To"] = to
        srv.sendmail(cfg["SMTP_FROM"], [to], msg.as_string())
        srv.quit()
    except Exception as e:
        return {"ok": False, "msg": f"发送失败：{str(e)[:120]}"}
    s = Session()
    im = s.get(InboundMail, mid)
    if im:
        im.status = "done"
        if im.lead_id:
            from app.models.models import SendLog
            s.add(SendLog(lead_id=im.lead_id, copy_id=0, subject=(subject or "Re:")[:200], status="sent"))
            s.add(FollowUp(lead_id=im.lead_id, type="邮件", content=f"已回复来信「{im.subject[:80]}」"))
    s.commit(); s.close()
    return {"ok": True, "msg": f"回复已发送至 {to}"}

@app.post("/api/inbox/{mid}/redraft")
def inbox_redraft(mid: int):
    """重新生成询盘回复草稿"""
    from app.models.models import InboundMail
    from app.services.inbound import _draft_reply
    s = Session()
    im = s.get(InboundMail, mid)
    if not im:
        s.close(); return {"ok": False, "msg": "邮件不存在"}
    draft = _draft_reply(im.from_name or im.from_email, im.subject, im.snippet or "", im.intent or "")
    s.close()
    if not draft:
        return {"ok": False, "msg": "草稿生成失败（请检查 LLM 配置）"}
    s = Session()
    im = s.get(InboundMail, mid)
    if im: im.draft_reply = draft
    s.commit(); s.close()
    return {"ok": True, "msg": "草稿已重新生成", "draft": draft}

@app.post("/api/inbox/{mid}/ignore")
def inbox_ignore(mid: int):
    from app.models.models import InboundMail
    s = Session(); im = s.get(InboundMail, mid)
    if im: im.status = "ignored"; s.commit()
    s.close()
    return {"ok": True}

@app.post("/api/inbox/{mid}/blacklist")
def inbox_blacklist(mid: int):
    """来信要求退订/投诉 → 抑制列表 + 线索拉黑"""
    from app.models.models import InboundMail
    s = Session()
    im = s.get(InboundMail, mid)
    if not im:
        s.close(); return {"ok": False, "msg": "邮件不存在"}
    _inbound.add_suppression(s, im.from_email, "unsubscribe")
    if im.lead_id:
        lead = s.get(Lead, im.lead_id)
        if lead: lead.status = "blacklist"
    im.status = "done"
    s.commit(); s.close()
    return {"ok": True, "msg": f"{im.from_email} 已加入抑制列表并拉黑"}

# ---------- 触达抑制列表 ----------
@app.get("/api/suppression")
def suppression_list(page: int = 1, size: int = 50):
    from app.models.models import SuppressionList
    s = Session()
    total = s.query(SuppressionList).count()
    rows = s.query(SuppressionList).order_by(SuppressionList.id.desc()).offset((page - 1) * size).limit(size).all()
    s.close()
    return {"total": total, "items": [{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in rows]}

@app.delete("/api/suppression/{sid}")
def suppression_del(sid: int):
    from app.models.models import SuppressionList
    s = Session()
    r = s.get(SuppressionList, sid)
    if r: s.delete(r); s.commit()
    s.close()
    return {"ok": True, "msg": "已移除（该邮箱重新参与发送）"}

# ---------- 自动驾驶 ----------
@app.get("/api/autopilot")
def autopilot_get():
    from app.db import Session as _S5
    from app.models.models import SysKv as _K
    s5 = _S5()
    kv = s5.get(_K, "last_autopilot_run")
    s5.close()
    return {"cfg": _ap.cfg_public(), "last_run": kv.value if kv else "", "worker": _bw_status()}

@app.post("/api/autopilot")
def autopilot_save(req: dict):
    _ap.save_cfg(req)
    return {"ok": True, "msg": "自动驾驶配置已保存，下一调度周期生效"}

@app.post("/api/autopilot/run-once")
def autopilot_run_once():
    if _ap.is_busy():
        return {"ok": False, "msg": "批量任务正在执行，请稍后再试"}
    _th.Thread(target=_ap.run_pipeline, daemon=True).start()
    return {"ok": True, "msg": "流水线已启动：深挖 → 校验 → 生成文案草稿（发送仍需人工确认）"}

# ---------- Prompt template ----------
DEFAULT_SYSTEM = """你是上海润衡国际物流有限公司的外贸开发信撰写专家。润衡是国际货运代理（海运/空运/铁路），核心优势：稳定舱位、有竞争力运价、一站式中欧班列与海外仓服务。
写一封中文外贸开发信（英文姓名场景可用英文），要求：
1. 100-300字，语气专业友好，不吹嘘
2. 只能引用【客户信息】中给出的事实，禁止编造客户业务细节
3. 必须包含退订说明（回复UNSUBSCRIBE即可退订）
4. 禁用词：最便宜、保证、第一、绝对
5. 输出JSON：{"subject": "邮件主题", "body": "正文"}"""

DEFAULT_USER_TPL = """【客户信息】
- 公司：{company}
- 决策人：{contact}（{title}）
- 行业：{industry}
- 省份：{province}
- 官网：{website}
- 出运航线：{lane}
- 主要货品：{commodity}
- 出运规模：{volume}
- 历史触达：已发送{send_count}次

【撰写要求】
结合该客户的行业和地区，说明我们能为其出口{industry}产品提供什么具体价值（如航线、时效、成本控制点），做到千人千面。
若客户有明确出运航线（{lane}非空），开头自然提及"注意到贵司在{lane}航线有稳定出运"，并围绕该航线给出承接价值；若为空则不提航线。
若已发送过邮件，本次换一个切入角度，避免重复。

【我方优势参考】
{selling_points}"""

DEFAULT_POINTS = """1. 舱位稳定：与多家船司长约，旺季不甩柜
2. 运价有竞争力：一手庄家直连
3. 中欧班列/海外仓：陆运替代方案，红海绕行期更稳妥
4. 上海口岸本地团队，响应快"""

@app.get("/api/prompt-templates")
def list_tpls():
    s = Session()
    rows = s.query(PromptTpl).order_by(PromptTpl.is_active.desc(), PromptTpl.id.desc()).all()
    out = [{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in rows]
    s.close()
    return {"items": out}

@app.post("/api/prompt-templates")
def create_tpl(req: dict):
    s = Session()
    t = PromptTpl(name=req.get("name", "新策略"), scene=req.get("scene", "通用触达"),
                  system=req.get("system", DEFAULT_SYSTEM), user_template=req.get("user_template", DEFAULT_USER_TPL),
                  selling_points=req.get("selling_points", DEFAULT_POINTS), is_active=False)
    s.add(t); s.commit()
    data = {"id": t.id}
    s.close()
    return {"ok": True, "id": data["id"]}

@app.put("/api/prompt-templates/{tid}")
def save_tpl2(tid: int, req: dict):
    s = Session(); r = s.get(PromptTpl, tid)
    if not r: s.close(); return {"ok": False, "msg": "模板不存在"}
    for k in ("name", "scene", "system", "user_template", "selling_points", "cta_exit_url", "cta_import_url", "track_base"):
        if k in req: setattr(r, k, req[k])
    from datetime import datetime as _dt
    r.updated_at = _dt.now(); s.commit(); s.close()
    return {"ok": True}

@app.post("/api/prompt-templates/{tid}/activate")
def activate_tpl(tid: int):
    s = Session()
    s.query(PromptTpl).update({PromptTpl.is_active: False})
    r = s.get(PromptTpl, tid)
    if r: r.is_active = True
    s.commit(); s.close()
    return {"ok": True, "msg": f"已启用「{r.name if r else ''}」，文案生成即刻生效"}

@app.delete("/api/prompt-templates/{tid}")
def del_tpl(tid: int):
    s = Session(); r = s.get(PromptTpl, tid)
    if not r: s.close(); return {"ok": False}
    if s.query(PromptTpl).count() <= 1: s.close(); return {"ok": False, "msg": "至少保留一个模板"}
    was_active = r.is_active
    s.delete(r); s.commit()
    if was_active:   # 删了激活的，自动激活另一个
        other = s.query(PromptTpl).first()
        if other: other.is_active = True; s.commit()
    s.close()
    return {"ok": True}

def ensure_tpl_columns():
    from sqlalchemy import text as _text
    stmts = ["ALTER TABLE prompt_templates ADD COLUMN scene VARCHAR(50) DEFAULT '通用触达'",
             "ALTER TABLE prompt_templates ADD COLUMN is_active INT DEFAULT 0",
             "ALTER TABLE prompt_templates ADD COLUMN cta_exit_url VARCHAR(200) DEFAULT ''",
             "ALTER TABLE prompt_templates ADD COLUMN cta_import_url VARCHAR(200) DEFAULT ''",
             "ALTER TABLE prompt_templates ADD COLUMN track_base VARCHAR(200) DEFAULT ''",
             "ALTER TABLE leads ADD COLUMN website VARCHAR(200) DEFAULT ''",
             "ALTER TABLE leads ADD COLUMN phone VARCHAR(100) DEFAULT ''",
             "ALTER TABLE leads ADD COLUMN note VARCHAR(200) DEFAULT ''",
             "ALTER TABLE leads ADD COLUMN address VARCHAR(200) DEFAULT ''",
             "ALTER TABLE leads ADD COLUMN is_partner INT DEFAULT 0",
             "ALTER TABLE leads ADD COLUMN replied INT DEFAULT 0",
             "ALTER TABLE leads ADD COLUMN email_valid VARCHAR(20) DEFAULT ''",
             "ALTER TABLE leads ADD COLUMN email_verified_at VARCHAR(30) DEFAULT ''",
             "ALTER TABLE leads ADD COLUMN send_count INT DEFAULT 0",
             "ALTER TABLE leads ADD COLUMN email_source_url VARCHAR(300) DEFAULT ''",
             "ALTER TABLE leads ADD COLUMN email_evidence VARCHAR(500) DEFAULT ''",
             "ALTER TABLE leads ADD COLUMN enrich_trace TEXT NULL"]
    with engine.connect() as conn:
        for q in stmts:
            try: conn.execute(_text(q))
            except Exception: pass

@app.get("/api/prompt-template")
def get_tpl():
    s = Session()
    try:
        r = s.query(PromptTpl).filter(PromptTpl.is_active == True).first()
    except Exception:
        s.rollback()
        ensure_tpl_columns()
        r = s.query(PromptTpl).filter(PromptTpl.is_active == True).first()
    if not r:
        r = PromptTpl(name="外贸开发信模板", system=DEFAULT_SYSTEM, user_template=DEFAULT_USER_TPL,
                      selling_points=DEFAULT_POINTS, is_active=True)
        s.add(r); s.commit()
    data = {"id": r.id, "name": r.name, "scene": r.scene, "system": r.system, "user_template": r.user_template,
            "selling_points": r.selling_points, "updated_at": r.updated_at.strftime("%Y-%m-%d %H:%M") if r.updated_at else ""}
    s.close(); return data

# ---------- Email finder ----------
@app.post("/api/leads/{lead_id}/find-email")
def find_email(lead_id: int):
    import requests as _rq
    _rq.packages.urllib3.disable_warnings()
    from app.services.email_finder import find
    s = Session(); l = s.get(Lead, lead_id)
    if not l: s.close(); return {"ok": False, "msg": "线索不存在"}
    if l.email: s.close(); return {"ok": True, "email": l.email, "via": "已有", "msg": l.email}
    r = find(l.website or "", l.company, l.contact)
    if r.get("email"):
        l.email = r["email"]; s.commit()
    s.close()
    return {"ok": bool(r.get("email")), **r}

# ---------- Generation with template ----------
from pydantic import BaseModel as _BM
class GenReq2(_BM):
    lead_ids: list[int]

@app.post("/api/copies/generate-v2")
def generate_v2(req: GenReq2):
    """千人千面生成：有 DeepSeek Key 走 LLM；无 Key 走模板填充（变量替换）"""
    tpl = get_tpl()
    import json as _json, os as _os
    p = _os.path.join(_os.path.dirname(__file__), "..", "config", ".env.json")
    cfg = _json.load(open(p)) if _os.path.exists(p) else {}
    provider = cfg.get("LLM_PROVIDER", "deepseek")
    key = cfg.get({"glm": "GLM_API_KEY"}.get(provider, "DEEPSEEK_API_KEY"))
    s = Session(); n = 0
    for lid in req.lead_ids:
        l = s.get(Lead, lid)
        if not l or l.status == "blacklist": continue
        vars_ = {"company": l.company, "contact": l.contact or "负责人", "title": l.title or "外贸经理",
                 "industry": l.industry or "产品", "province": l.province or "", "website": l.website or "",
                 "lane": l.lane or "", "commodity": l.commodity or "", "volume": l.volume or "",
                 "send_count": l.send_count or 0, "selling_points": tpl["selling_points"]}
        if key:
            import requests as _rq
            user_msg = tpl["user_template"]
            for k2, v2 in vars_.items(): user_msg = user_msg.replace("{" + k2 + "}", str(v2))
            try:
                if provider == "glm":
                    url2 = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
                    model2 = "glm-4-flash"   # 智谱免费模型
                    extra = {}
                else:
                    url2 = "https://api.deepseek.com/chat/completions"
                    model2 = "deepseek-chat"
                    extra = {"response_format": {"type": "json_object"}}
                r = _rq.post(url2, headers={"Authorization": f"Bearer {key}"},
                             json={"model": model2, "messages": [
                                 {"role": "system", "content": tpl["system"]}, {"role": "user", "content": user_msg}],
                                 "temperature": 0.7, "max_tokens": 800, **extra},
                             timeout=60)
                txt = r.json()["choices"][0]["message"]["content"]
                m2 = re.search(r"\{[\s\S]*\}", txt)
                content = _json.loads(m2.group(0) if m2 else txt)
                subj, body = content.get("subject", ""), content.get("body", "")
            except Exception:
                subj = body = None
        else:
            subj, body = None, None
        if not subj:  # 模板填充兜底（无Key/LLM失败）
            angle = "稳定舱位与运价方案" if not vars_["send_count"] else "红海绕行期的替代航线建议"
            subj = f"{vars_['company'][:6]}{vars_['industry']}出口 · {angle}"
            lane_hook = f"注意到贵司近期在{vars_['lane']}航线有稳定出运，" if vars_["lane"] else ""
            body = (f"{vars_['contact']}您好，\n\n{lane_hook}注意到{vars_['company']}位于{vars_['province']}，主营{vars_['industry']}。"
                    f"作为上海一类货代，我们可为贵司出口{vars_['industry']}提供{angle}，舱位稳定、运价直连。\n\n"
                    f"如方便，欢迎回复沟通贵司主要航线。\n\n（如不希望再收到此类邮件，回复UNSUBSCRIBE即可退订）\n\n上海润衡国际物流")
        s.add(Copy(lead_id=l.id, subject=subj[:200], body=body, status="pending"))
        l.status = "copying"; n += 1
    s.commit(); s.close()
    return {"ok": True, "generated": n, "mode": f"LLM({provider})" if key else "模板填充(未配LLM Key)"}

# ---------- Send log ----------
class SendReq(_BM):
    lead_id: int
    copy_id: int = 0
    subject: str = ""

@app.post("/api/sends/record")
def record_send(req: SendReq):
    from app.models.models import SendLog
    from datetime import datetime as _dt
    s = Session()
    s.add(SendLog(lead_id=req.lead_id, copy_id=req.copy_id, subject=req.subject[:200], status="sent", sent_at=_dt.now()))
    l = s.get(Lead, req.lead_id)
    if l: l.send_count = (l.send_count or 0) + 1
    s.commit(); s.close(); return {"ok": True}

@app.get("/api/sends")
def list_sends(lead_id: int = 0, page: int = 1, size: int = 15):
    from app.models.models import SendLog
    s = Session()
    q = s.query(SendLog)
    if lead_id: q = q.filter(SendLog.lead_id == lead_id)
    total = q.count()
    rows = q.order_by(SendLog.id.desc()).offset((page-1)*size).limit(size).all()
    leads = {l.id: l for l in s.query(Lead).all()}
    s.close()
    return {"total": total, "items": [{**{c.name: getattr(r, c.name) for c in r.__table__.columns},
             "company": leads.get(r.lead_id).company if leads.get(r.lead_id) else "", "email": leads.get(r.lead_id).email if leads.get(r.lead_id) else ""} for r in rows]}

# ---------- API Key settings ----------
@app.get("/api/settings")
def get_settings():
    import json as _j, os as _os
    p = _os.path.join(_os.path.dirname(__file__), "..", "config", ".env.json")
    cfg = _j.load(open(p)) if _os.path.exists(p) else {}
    def mask(v): return (v[:6] + "****" + v[-4:]) if v and len(v) > 12 else ("已配置" if v else "")
    from app.services.enrich import PROVIDERS
    providers = []
    for pid, pd in PROVIDERS.items():
        k = cfg.get(pd["key_field"])
        providers.append({"id": pid, "name": {"glm": "智谱 GLM", "deepseek": "DeepSeek", "doubao": "豆包(火山方舟)",
                          "openai": "OpenAI", "claude": "Claude", "gemini": "Gemini"}[pid],
                          "model": cfg.get("LLM_MODEL") or pd["model"],
                          "configured": bool(k), "masked": mask(k), "key_field": pd["key_field"]})
    return {"providers": providers, "active": cfg.get("LLM_PROVIDER", ""),
            "llm_model": cfg.get("LLM_MODEL", ""), "serper_ok": bool(cfg.get("SERPER_API_KEY")),
            "serper_masked": mask(cfg.get("SERPER_API_KEY")),
            "bol_ok": bool(cfg.get("BOL_API_KEY")), "bol_masked": mask(cfg.get("BOL_API_KEY"))}

@app.post("/api/settings")
def save_settings(req: dict):
    import json as _j, os as _os
    p = _os.path.join(_os.path.dirname(__file__), "..", "config", ".env.json")
    cfg = _j.load(open(p)) if _os.path.exists(p) else {}
    pid = req.get("provider")
    if pid:
        from app.services.enrich import PROVIDERS
        if pid not in PROVIDERS: return {"ok": False, "msg": "未知厂商"}
        cfg["LLM_PROVIDER"] = pid
        key = req.get("api_key", "").strip()
        if key and "****" not in key:
            cfg[PROVIDERS[pid]["key_field"]] = key
        model = (req.get("model") or "").strip()
        if model: cfg["LLM_MODEL"] = model
    if req.get("serper_key") and "****" not in req.get("serper_key"):
        cfg["SERPER_API_KEY"] = req["serper_key"].strip()
    if req.get("bol_key") and "****" not in req.get("bol_key"):
        cfg["BOL_API_KEY"] = req["bol_key"].strip()
    fd = _os.open(p, _os.O_WRONLY | _os.O_CREAT | _os.O_TRUNC, 0o600)
    with _os.fdopen(fd, "w") as f: _j.dump(cfg, f, ensure_ascii=False, indent=2)
    return {"ok": True}

@app.post("/api/llm/test")
def llm_test(req: dict):
    """连通测试：保存后自动调用。可选发真实测试消息"""
    import json as _j, os as _os, re as _re
    p = _os.path.join(_os.path.dirname(__file__), "..", "config", ".env.json")
    cfg = _j.load(open(p)) if _os.path.exists(p) else {}
    provider = req.get("provider") or cfg.get("LLM_PROVIDER", "")
    from app.services.enrich import PROVIDERS, _call_llm
    if provider not in PROVIDERS: return {"ok": False, "msg": "未知的模型厂商"}
    key = cfg.get(PROVIDERS[provider]["key_field"])
    if not key: return {"ok": False, "msg": f"该厂商的 Key 未保存，请先保存配置"}
    model = cfg.get("LLM_MODEL") or PROVIDERS[provider]["model"]
    try:
        txt = _call_llm(provider, key, model, "你是测试助手", '请输出JSON：{"ping": "pong"}')
        return {"ok": True, "msg": f"✅ {provider}({model}) 连通成功，模型真实响应：{txt[:120]}"}
    except Exception as e:
        return {"ok": False, "msg": f"❌ 调用失败（{provider}/{model}）：{str(e)[:150]}。请检查 Key 是否有效、模型名是否正确、网络是否可达"}

# ---------- 真实邮件发送（企业邮箱 SMTP） ----------
@app.get("/api/send-config")
def get_send_config():
    import json as _j, os as _os
    p = _os.path.join(_os.path.dirname(__file__), "..", "config", ".env.json")
    cfg = _j.load(open(p)) if _os.path.exists(p) else {}
    def mask(v): return (v[:3] + "****") if v else ""
    imap_user = cfg.get("IMAP_USER") or cfg.get("SMTP_USER") or ""
    return {"smtp_host": cfg.get("SMTP_HOST", ""), "smtp_port": cfg.get("SMTP_PORT", 465),
            "smtp_user": cfg.get("SMTP_USER", ""), "smtp_pass": mask(cfg.get("SMTP_PASS")),
            "smtp_from": cfg.get("SMTP_FROM", ""), "daily_cap": cfg.get("SEND_DAILY_CAP", 80),
            "configured": bool(cfg.get("SMTP_HOST") and cfg.get("SMTP_USER")),
            "imap_host": cfg.get("IMAP_HOST") or "imap.exmail.qq.com", "imap_port": cfg.get("IMAP_PORT", 993),
            "imap_user": imap_user, "imap_pass": mask(cfg.get("IMAP_PASS")),
            "imap_configured": bool(imap_user and (cfg.get("IMAP_PASS") or cfg.get("SMTP_PASS")))}

class SendCfgReq(_BM):
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_pass: str = ""
    smtp_from: str = ""
    daily_cap: int = 80
    imap_host: str = ""
    imap_port: int = 993
    imap_user: str = ""
    imap_pass: str = ""

@app.post("/api/send-config")
def save_send_config(req: SendCfgReq):
    import json as _j, os as _os
    p = _os.path.join(_os.path.dirname(__file__), "..", "config", ".env.json")
    cfg = _j.load(open(p)) if _os.path.exists(p) else {}
    cfg.update({"SMTP_HOST": req.smtp_host.strip(), "SMTP_PORT": req.smtp_port,
                "SMTP_USER": req.smtp_user.strip(), "SMTP_FROM": (req.smtp_from or req.smtp_user).strip(),
                "SEND_DAILY_CAP": req.daily_cap})
    if req.smtp_pass and "****" not in req.smtp_pass:
        cfg["SMTP_PASS"] = req.smtp_pass
    # IMAP（回信工作台用；不填则复用 SMTP 账号与密码）
    cfg["IMAP_HOST"] = (req.imap_host or "imap.exmail.qq.com").strip()
    cfg["IMAP_PORT"] = req.imap_port or 993
    cfg["IMAP_USER"] = (req.imap_user or req.smtp_user).strip()
    if req.imap_pass and "****" not in req.imap_pass:
        cfg["IMAP_PASS"] = req.imap_pass
    fd = _os.open(p, _os.O_WRONLY | _os.O_CREAT | _os.O_TRUNC, 0o600)
    with _os.fdopen(fd, "w") as f: _j.dump(cfg, f, ensure_ascii=False, indent=2)
    return {"ok": True}

@app.post("/api/send-config/test")
def test_smtp():
    import smtplib, socket, json as _j, os as _os
    p = _os.path.join(_os.path.dirname(__file__), "..", "config", ".env.json")
    cfg = _j.load(open(p)) if _os.path.exists(p) else {}
    if not cfg.get("SMTP_HOST"): return {"ok": False, "msg": "请先保存 SMTP 配置"}
    steps = []
    srv = None
    try:
        port = int(cfg.get("SMTP_PORT") or 465)
        steps.append(f"① 连接 {cfg['SMTP_HOST']}:{port} …")
        if port == 465:
            srv = smtplib.SMTP_SSL(cfg["SMTP_HOST"], port, timeout=15)
        else:
            srv = smtplib.SMTP(cfg["SMTP_HOST"], port, timeout=15)
        steps.append("② 连接成功，开始握手 …")
        srv.ehlo("test")
        if port != 465:
            srv.starttls(); srv.ehlo("test")
            steps.append("③ TLS 加密已开启")
        steps.append("④ 登录中 …")
        srv.login(cfg["SMTP_USER"], cfg["SMTP_PASS"])
        steps.append("⑤ 登录成功 ✓")
        srv.quit()
        return {"ok": True, "msg": " | ".join(steps)}
    except smtplib.SMTPAuthenticationError as e:
        return {"ok": False, "msg": " | ".join(steps) + f" → 登录被拒：账号或授权码错误（企业邮箱通常要用『客户端专用密码』而不是网页登录密码）{str(e)[:80]}"}
    except (smtplib.SMTPConnectError, socket.timeout, ConnectionRefusedError, OSError) as e:
        return {"ok": False, "msg": " | ".join(steps) + f" → 连不上服务器：检查服务器地址/端口/服务器出网{str(e)[:80]}"}
    except Exception as e:
        return {"ok": False, "msg": " | ".join(steps) + f" → 失败: {str(e)[:100]}"}

_send_lock = _th.Lock()
_send_status = {"running": False, "sent": 0, "total": 0, "current": "", "failed": 0}

@app.get("/api/send-batch/status")
def send_batch_status():
    return _send_status

@app.get("/api/send-queue")
def send_queue():
    """待发送队列：文案已确认 + 邮箱有效/存疑 + 今日未发过 + 不在抑制列表"""
    s = Session()
    from app.models.models import SendLog, SuppressionList
    from datetime import datetime as _dt
    today = _dt.now().strftime("%Y-%m-%d")
    sent_today_ids = [r.lead_id for r in s.query(SendLog).filter(SendLog.sent_at.like(f"{today}%")).all()]
    sup = {x.email.lower() for x in s.query(SuppressionList).all()}
    rows = (s.query(Copy, Lead)
            .join(Lead, Copy.lead_id == Lead.id)
            .filter(Copy.status == "confirmed", Lead.email != "", Lead.is_partner == 0,
                    Lead.email_valid.in_(("valid", "catchall")))
            .all())
    s.close()
    items = []
    for cp, l in rows:
        if l.id in sent_today_ids: continue
        if l.email.lower() in sup: continue   # 抑制列表（退订/退信）强制过滤
        items.append({"copy_id": cp.id, "lead_id": l.id, "company": l.company,
                      "email": l.email, "subject": cp.subject, "email_valid": l.email_valid})
    return {"items": items}

@app.post("/api/send-batch")
def send_batch(copy_ids: list[int] = [], limit: int = 10):
    if not copy_ids:
        return {"ok": False, "msg": "请先在待发送队列中勾选要发送的记录"}
    """真实批量发送：只发「文案已确认 + 邮箱有效/存疑」的线索，随机间隔 6-12s，日上限80封"""
    import random as _rd, smtplib, time as _t2
    from email.mime.text import MIMEText
    from email.header import Header
    if _send_lock.locked():
        return {"ok": False, "msg": "发送任务已在运行中"}
    def _job():
        from app.services.verify import verify
        from app.models.models import SendLog
        from datetime import datetime as _dt
        with _send_lock:
            s = Session()
            cfg_s = get_send_config()
            if not cfg_s["configured"]:
                s.close(); _send_status["running"] = False; return
            import json as _j, os as _os
            cfg = _j.load(open(_os.path.join(_os.path.dirname(__file__), "..", "config", ".env.json")))
            today = _dt.now().strftime("%Y-%m-%d")
            sent_today = s.query(SendLog).filter(SendLog.sent_at.like(f"{today}%"), SendLog.status == "sent").count()
            cap = cfg.get("SEND_DAILY_CAP", 80)
            remain = cap - sent_today
            if remain <= 0:
                t = s.get(Copy, 0)
                s.close(); _send_status.update(running=False)
                _send_status["current"] = f"已达今日上限 {cap} 封，明日再发"
                return
            n = min(limit, remain)
            # 取：文案已确认 + 线索邮箱 valid/catchall + 今日未发过 + 不在抑制列表
            from app.models.models import SuppressionList
            sup = {x.email.lower() for x in s.query(SuppressionList).all()}
            rows = (s.query(Copy, Lead)
                    .join(Lead, Copy.lead_id == Lead.id)
                    .filter(Copy.id.in_(copy_ids), Copy.status == "confirmed", Lead.email != "",
                            Lead.email_valid.in_(("valid", "catchall"))).limit(n).all())
            s.close()
            rows = [(cp, l) for cp, l in rows if l.email.lower() not in sup]
            _send_status.update(running=True, sent=0, total=len(rows), failed=0, current="")
            ok_cnt = fail_cnt = 0
            for i, (cp, l) in enumerate(rows):
                _send_status["current"] = f"{l.company} ← {l.email}"
                try:
                    if cfg.get("SMTP_PORT") == 465:
                        srv = smtplib.SMTP_SSL(cfg["SMTP_HOST"], 465, timeout=20)
                    else:
                        srv = smtplib.SMTP(cfg["SMTP_HOST"], cfg.get("SMTP_PORT", 587), timeout=20)
                        srv.starttls()
                    srv.login(cfg["SMTP_USER"], cfg["SMTP_PASS"])
                    msg = MIMEText(cp.body or "", "plain", "utf-8")
                    msg["Subject"] = Header(cp.subject or "合作意向", "utf-8")
                    msg["From"] = cfg["SMTP_FROM"]
                    msg["To"] = l.email
                    srv.sendmail(cfg["SMTP_FROM"], [l.email], msg.as_string())
                    srv.quit()
                    s = Session()
                    s.add(SendLog(lead_id=l.id, copy_id=cp.id, subject=cp.subject[:200], status="sent"))
                    lead = s.get(Lead, l.id)
                    if lead: lead.send_count = (lead.send_count or 0) + 1
                    cp.status = "sent"
                    s.commit(); s.close()
                    ok_cnt += 1
                except smtplib.SMTPAuthenticationError:
                    _send_status["current"] = "SMTP 登录被拒（账号/授权码错误），批次已中止，未误伤抑制列表"
                    break
                except Exception as e:
                    s = Session()
                    s.add(SendLog(lead_id=l.id, copy_id=cp.id, subject=cp.subject[:200], status="bounce"))
                    # 收件方明确拒收（退信）→ 进抑制列表，不再重复打
                    if isinstance(e, (smtplib.SMTPRecipientsRefused, smtplib.SMTPDataFailed)):
                        from app.services.inbound import add_suppression
                        add_suppression(s, l.email, "bounce")
                        lead2 = s.get(Lead, l.id)
                        if lead2: lead2.email_valid = "invalid"
                    s.commit(); s.close()
                    fail_cnt += 1
                _send_status.update(sent=ok_cnt, failed=fail_cnt)
                if i < len(rows) - 1:
                    _t2.sleep(_rd.uniform(6, 12))   # 发信节奏：随机6-12s，模拟人工
            _send_status["running"] = False
    _th.Thread(target=_job, daemon=True).start()
    return {"ok": True, "msg": f"批量发送已启动（本批最多{limit}封，随机间隔6-12s，日上限80封）"}

@app.post("/api/send-config/send-test")
def send_test_email(req: dict):
    """发送一封真实测试邮件到指定邮箱（默认发给自己）"""
    import smtplib, socket, json as _j, os as _os
    from email.mime.text import MIMEText
    from email.header import Header
    p = _os.path.join(_os.path.dirname(__file__), "..", "config", ".env.json")
    cfg = _j.load(open(p)) if _os.path.exists(p) else {}
    if not cfg.get("SMTP_HOST"): return {"ok": False, "msg": "请先保存 SMTP 配置"}
    to = req.get("to") or cfg.get("SMTP_USER")
    try:
        port = int(cfg.get("SMTP_PORT") or 465)
        srv = smtplib.SMTP_SSL(cfg["SMTP_HOST"], port, timeout=20) if port == 465 else smtplib.SMTP(cfg["SMTP_HOST"], port, timeout=20)
        if port != 465: srv.starttls()
        srv.login(cfg["SMTP_USER"], cfg["SMTP_PASS"])
        body = ("这是一封来自「润衡·外贸客户开发系统」的测试邮件。\n\n"
                f"如果您收到了这封邮件，说明 SMTP 发信通道配置成功：\n"
                f"发件邮箱：{cfg.get('SMTP_USER')}\n服务器：{cfg.get('SMTP_HOST')}:{port}\n时间：{_dt_now()}\n\n"
                "接下来即可使用系统的批量触达功能（发送前请确认文案并遵守触达合规规则）。")
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = Header("【系统测试】外贸客户开发系统发信通道验证", "utf-8")
        msg["From"] = cfg["SMTP_FROM"]
        msg["To"] = to
        srv.sendmail(cfg["SMTP_FROM"], [to], msg.as_string())
        srv.quit()
        return {"ok": True, "msg": f"✅ 测试邮件已真实发送至 {to}，请去收件箱查收（若无请检查垃圾箱）"}
    except smtplib.SMTPAuthenticationError as e:
        return {"ok": False, "msg": f"登录被拒：账号/授权码错误 {str(e)[:80]}"}
    except Exception as e:
        return {"ok": False, "msg": f"发送失败：{str(e)[:120]}"}

def _dt_now():
    from datetime import datetime
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

# ---------- CSV 导入 ----------
TEMPLATE_HEADERS = ["公司名称", "联系人", "职位", "企业邮箱", "电话", "官网", "行业", "省份", "合作状态",
                    "起运港", "目的港", "商品", "箱量", "最近出运", "备注"]

@app.get("/api/import/template")
def import_template():
    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(TEMPLATE_HEADERS)
    w.writerow(["苏州某某五金工具有限公司", "王强", "外贸经理", "wang@company.cn", "0512-66667777", "www.company.cn", "五金工具", "苏州", "未合作",
                "上海", "汉堡", "紧固件", "40HQ*6/月", "2026-11-28", "展会认识的客户"])
    w.writerow(["宁波某某汽配股份有限公司", "李敏", "总经理", "", "", "www.auto-parts.com", "汽配", "宁波", "已合作",
                "宁波", "洛杉矶", "汽车配件", "月均15柜", "2026-12-05", "老客户"])
    from fastapi.responses import Response
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=lead_import_template.csv"})

@app.post("/api/import")
async def import_csv(file: UploadFile):
    import csv, io
    from fastapi import HTTPException
    from app.services.ingest import ingest as _ingest
    # 大小限制 10MB
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(400, "文件超过 10MB 限制")
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "仅支持 .csv 文件")
    # 编码自适应（Excel 导出常为 GBK）
    text = None
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            text = data.decode(enc)
            if enc == "gbk" and "公司" not in text and "," not in text: continue
            break
        except Exception: continue
    if not text: raise HTTPException(400, "无法识别文件编码，请另存为 UTF-8 CSV")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or len(rows) < 2: raise HTTPException(400, "文件为空或只有表头")
    header = [h.strip() for h in rows[0]]
    # 列名校验：必须包含 公司名称
    if "公司名称" not in header:
        raise HTTPException(400, f"表头缺少必需列「公司名称」。请下载模板按格式填写（当前表头：{header[:6]}...）")
    idx = {h: i for i, h in enumerate(header)}
    lead_rows, invalid = [], []
    EMAIL_OK = __import__("re").compile(r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$")
    for ln, r in enumerate(rows[1:], start=2):
        if not any(x.strip() for x in r): continue
        get = lambda k: r[idx[k]].strip() if k in idx and idx[k] < len(r) else ""
        comp = get("公司名称")
        if not comp:
            invalid.append({"line": ln, "reason": "公司名称为空"}); continue
        email = get("企业邮箱")
        if email and not EMAIL_OK.match(email):
            invalid.append({"line": ln, "reason": f"邮箱格式错误: {email}"}); email = ""
        partner = 1 if get("合作状态") in ("已合作", "是", "合作中") else 0
        lead_rows.append({"company": comp[:200], "contact": get("联系人")[:50], "title": get("职位")[:50], "is_partner": partner,
                          "email": email[:200], "phone": get("电话")[:100], "website": get("官网")[:200],
                          "industry": get("行业")[:50], "province": get("省份")[:30],
                          "pol": get("起运港")[:60], "pod": get("目的港")[:60],
                          "commodity": get("商品")[:100], "volume": get("箱量")[:60],
                          "last_ship_at": get("最近出运")[:30],
                          "note": get("备注")[:200]})
    added, dup, ids, lane_merged = _ingest(lead_rows, "手动导入")
    # 手动导入的电话/备注/来源需要落库（ingest 不覆盖 phone/note）
    s = Session()
    for lid, lr in zip(ids, [r for r in lead_rows]):
        l = s.get(Lead, lid)
        if l:
            if lr.get("phone"): l.phone = lr["phone"]
            if lr.get("note"): l.note = lr["note"]
    s.commit(); s.close()
    return {"ok": True, "total": len(lead_rows) + len(invalid), "imported": added,
            "dup": dup, "lane_merged": lane_merged, "invalid": invalid[:20], "invalid_count": len(invalid)}

# ---------- 合作标记 / 过滤 ----------
@app.post("/api/leads/{lead_id}/partner")
def mark_partner(lead_id: int, val: int = 1):
    s = Session(); l = s.get(Lead, lead_id)
    if l: l.is_partner = val
    s.commit(); s.close(); return {"ok": True}

@app.get("/api/followups/{lead_id}")
def get_followups(lead_id: int):
    from app.models.models import FollowUp as F
    s = Session()
    rows = s.query(F).filter(F.lead_id == lead_id).order_by(F.id.desc()).all()
    s.close()
    return {"items": [{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in rows]}

class FuReq(_BM):
    lead_id: int
    type: str = "跟进"
    content: str
    next_action: str = ""
    next_at: str = ""

@app.post("/api/followups")
def add_followup(req: FuReq):
    from app.models.models import FollowUp as F
    from datetime import datetime as _dt
    s = Session()
    s.add(F(lead_id=req.lead_id, type=req.type, content=req.content, next_action=req.next_action, next_at=req.next_at))
    l = s.get(Lead, req.lead_id)
    if l and req.type == "回复":
        l.replied = 1
        if l.status in ("new", "copying", "ready"): l.status = "replied"
    s.commit(); s.close()
    return {"ok": True}

# ---------- 邮件追踪（打开/点击埋点，公开接口） ----------
def _track_sig(log_id):
    import hashlib, json as _j, os as _os
    p = _os.path.join(_os.path.dirname(__file__), "..", "config", ".env.json")
    secret = _j.load(open(p)).get("AUTH_SECRET", "fallback") if _os.path.exists(p) else "fallback"
    return hashlib.md5(f"{log_id}:{secret}".encode()).hexdigest()[:10]

@app.get("/api/track/open/{log_id}/{sig}")
def track_open(log_id: int, sig: str):
    from fastapi.responses import Response
    if sig != _track_sig(log_id): return Response(status_code=404)
    from app.models.models import EmailEvent as E
    from datetime import datetime as _dt
    s = Session()
    lg = s.query(SendLog).get(log_id)
    ld = s.get(Lead, lg.lead_id) if lg and lg.lead_id else None
    s.add(E(send_log_id=log_id, lead_id=lg.lead_id if lg else None, event="open", detail=(ld.company[:30] if ld else "")))
    s.commit(); s.close()
    # 1x1透明gif
    return Response(b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;",
                    media_type="image/gif")

@app.get("/api/track/click/{log_id}/{sig}/{btn}")
def track_click(log_id: int, sig: str, btn: str):
    from fastapi.responses import RedirectResponse
    from app.models.models import EmailEvent as E
    from datetime import datetime as _dt
    if sig != _track_sig(log_id): return Response(status_code=404)
    s = Session()
    lg = s.query(SendLog).get(log_id)
    ld = s.get(Lead, lg.lead_id) if lg and lg.lead_id else None
    s.add(E(send_log_id=log_id, lead_id=lg.lead_id if lg else None, event=f"click_{btn}", detail=(ld.company[:30] if ld else "")))
    tpl = s.query(PromptTpl).filter(PromptTpl.is_active == True).first()
    s.commit(); s.close()
    defaults = {"exit": "https://www.shafob.cn/", "import": "https://www.import-580.cn/"}
    target = (tpl.cta_exit_url if btn == "exit" and tpl and tpl.cta_exit_url else
              tpl.cta_import_url if btn == "import" and tpl and tpl.cta_import_url else
              TRACK_URLS.get(btn, "https://www.runsent.com"))
    return RedirectResponse(target)

TRACK_URLS = {"exit": "https://www.shafob.cn/", "import": "https://www.import-580.cn/"}   # 出口→银柳 进口→进口580

# 发送时改用 HTML 邮件（带追踪像素+CTA按钮）
@app.post("/api/send-batch/v2")
def send_batch_v2(copy_ids: list[int] = []):
    """v2: HTML邮件 + 打开/点击追踪"""
    if not copy_ids:
        return {"ok": False, "msg": "请先勾选要发送的记录"}
    import random as _rd, smtplib, time as _t2, json as _j, os as _os
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    from email.header import Header
    if _send_lock.locked():
        return {"ok": False, "msg": "发送任务已在运行中"}
    def _job():
        from app.models.models import SendLog, EmailEvent as E
        from datetime import datetime as _dt
        with _send_lock:
            cfg = _j.load(open(_os.path.join(_os.path.dirname(__file__), "..", "config", ".env.json")))
            s = Session()
            from app.models.models import SuppressionList
            sup = {x.email.lower() for x in s.query(SuppressionList).all()}
            rows = (s.query(Copy, Lead).join(Lead, Copy.lead_id == Lead.id)
                    .filter(Copy.id.in_(copy_ids), Lead.is_partner == 0,
                            Lead.email_valid.in_(("valid", "catchall"))).all())
            s.close()
            rows = [(cp, l) for cp, l in rows if l.email.lower() not in sup]
            _send_status.update(running=True, sent=0, total=len(rows), failed=0, current="")
            ok_cnt = fail_cnt = 0
            for i, (cp, l) in enumerate(rows):
                _send_status["current"] = f"{l.company} ← {l.email}"
                try:
                    s = Session()
                    lg = SendLog(lead_id=l.id, copy_id=cp.id, subject=cp.subject[:200], status="sent")
                    s.add(lg); s.commit(); log_id = lg.id; s.close()
                    sig = _track_sig(log_id)
                    s2 = Session(); tpl = s2.query(PromptTpl).filter(PromptTpl.is_active == True).first(); s2.close()
                    exit_url = (tpl.cta_exit_url if tpl and tpl.cta_exit_url else "https://www.shafob.cn/")
                    import_url = (tpl.cta_import_url if tpl and tpl.cta_import_url else "https://www.import-580.cn/")
                    base = (tpl.track_base if tpl and tpl.track_base else cfg.get("TRACK_BASE", "http://124.222.168.42:8000"))
                    html = (f'<div style="font-family:Arial,sans-serif;font-size:14px;line-height:1.8;color:#333;white-space:pre-wrap">{cp.body}</div>'
                            f'<div style="margin-top:24px">'
                            f'<a href="{base}/api/track/click/{log_id}/{sig}/exit" style="background:#1d39c4;color:#fff;padding:10px 22px;border-radius:4px;text-decoration:none;font-size:14px">了解更多出口 →</a> '
                            f'<a href="{base}/api/track/click/{log_id}/{sig}/import" style="border:1px solid #1d39c4;color:#1d39c4;padding:10px 22px;border-radius:4px;text-decoration:none;font-size:14px;margin-left:8px">了解更多进口 →</a></div>'
                            f'<img src="{base}/api/track/open/{log_id}/{sig}" width="1" height="1" />')
                    msg = MIMEMultipart("alternative")
                    msg["Subject"] = Header(cp.subject or "合作意向", "utf-8")
                    msg["From"] = cfg["SMTP_FROM"]
                    msg["To"] = l.email
                    msg.attach(MIMEText(cp.body or "", "plain", "utf-8"))
                    msg.attach(MIMEText(html, "html", "utf-8"))
                    port = int(cfg.get("SMTP_PORT") or 465)
                    srv = smtplib.SMTP_SSL(cfg["SMTP_HOST"], port, timeout=20) if port == 465 else smtplib.SMTP(cfg["SMTP_HOST"], port, timeout=20)
                    if port != 465: srv.starttls()
                    srv.login(cfg["SMTP_USER"], cfg["SMTP_PASS"])
                    srv.sendmail(cfg["SMTP_FROM"], [l.email], msg.as_string())
                    srv.quit()
                    s = Session()
                    lead = s.get(Lead, l.id)
                    if lead: lead.send_count = (lead.send_count or 0) + 1
                    cp.status = "sent"
                    s.commit(); s.close()
                    ok_cnt += 1
                except smtplib.SMTPAuthenticationError:
                    _send_status["current"] = "SMTP 登录被拒（账号/授权码错误），批次已中止，未误伤抑制列表"
                    break
                except Exception as e:
                    s = Session()
                    s.add(SendLog(lead_id=l.id, copy_id=cp.id, subject=cp.subject[:200], status="bounce"))
                    if isinstance(e, (smtplib.SMTPRecipientsRefused, smtplib.SMTPDataFailed)):
                        from app.services.inbound import add_suppression
                        add_suppression(s, l.email, "bounce")
                        lead2 = s.get(Lead, l.id)
                        if lead2: lead2.email_valid = "invalid"
                    s.commit(); s.close()
                    fail_cnt += 1
                _send_status.update(sent=ok_cnt, failed=fail_cnt)
                if i < len(rows) - 1: _t2.sleep(_rd.uniform(6, 12))
            _send_status["running"] = False
    _th.Thread(target=_job, daemon=True).start()
    return {"ok": True, "msg": "批量发送已启动（HTML邮件+追踪）"}

@app.get("/api/send-events/{log_id}")
def send_events(log_id: int):
    from app.models.models import EmailEvent as E
    s = Session()
    rows = s.query(E).filter(E.send_log_id == log_id).order_by(E.id.desc()).all()
    s.close()
    return {"items": [{"event": r.event, "created_at": r.created_at.strftime("%m-%d %H:%M:%S")} for r in rows]}

# ---------- 手动录入客户 ----------
def _push_lead_cloud(lead_id):
    """单条线索双向同步：本地为准，云端 UPSERT（后台线程，失败不影响主流程）"""
    import threading as _t4, pymysql as _pm
    def _go():
        try:
            s = Session(); l = s.get(Lead, lead_id); s.close()
            if not l: return
            import json as _j, os as _os
            cfg = _j.load(open(_os.path.join(_os.path.dirname(__file__), "..", "config", ".env.json")))
            ch = _j.load(open(_os.path.join(_os.path.dirname(__file__), "..", "config", "db.json")))
            if ch.get("driver") != "mysql": return
            cloud = _pm.connect(host=ch["cloud_host"], port=ch.get("cloud_port", 3306), user=ch["cloud_user"],
                                password=ch["cloud_password"], database=ch["cloud_database"], charset="utf8mb4")
            cur = cloud.cursor()
            cols = ["id","company","contact","title","email","website","phone","note","address","industry",
                    "province","source","score","status","send_count","is_partner","replied","email_valid","email_verified_at","created_at",
                    "pol","pod","lane","commodity","volume","last_ship_at"]
            vals = [getattr(l, c) for c in cols]
            upd = ",".join(f"`{c}`=%s" for c in cols[1:])
            cur.execute(f"INSERT INTO leads ({','.join('`'+c+'`' for c in cols)}) VALUES ({','.join(['%s']*len(cols))}) "
                        f"ON DUPLICATE KEY UPDATE {upd}", vals + vals[1:])
            cloud.commit(); cloud.close()
        except Exception as e:
            print(f"⚠️ 云端同步失败(线索{lead_id}): {str(e)[:80]}")
    _t4.Thread(target=_go, daemon=True).start()

class ManualLeadReq(_BM):
    company: str
    contact: str = ""
    title: str = ""
    email: str = ""
    phone: str = ""
    website: str = ""
    industry: str = ""
    province: str = ""
    note: str = ""
    is_partner: int = 0

@app.post("/api/leads/manual")
def create_manual_lead(req: ManualLeadReq):
    import re as _re
    if not req.company.strip():
        return {"ok": False, "msg": "公司名称必填"}
    email = req.email.strip()
    if email and not _re.match(r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$", email):
        return {"ok": False, "msg": f"邮箱格式错误: {email}"}
    s = Session()
    exist = s.query(Lead).filter(Lead.company == req.company.strip()).first()
    if exist:
        s.close()
        return {"ok": False, "msg": f"该客户已存在于线索池（{exist.company}，来源：{exist.source}），请勿重复录入"}
    l = Lead(company=req.company.strip()[:200], contact=req.contact.strip()[:50], title=req.title.strip()[:50],
             email=email[:200], phone=req.phone.strip()[:100], website=req.website.strip()[:200],
             industry=req.industry.strip()[:50], province=req.province.strip()[:30], note=req.note.strip()[:200],
             is_partner=req.is_partner, source="手动录入", score=70, status="new")
    s.add(l); s.commit(); lid = l.id; s.close()
    _push_lead_cloud(lid)   # 双写云端
    return {"ok": True, "id": lid, "msg": f"客户已录入（来源：手动录入）并同步云端"}

@app.post("/api/sync-cloud")
def sync_cloud_all():
    """全量推送：本地 leads/followups → 云端 UPSERT（部署/兜底用）"""
    import threading as _t5, pymysql as _pm
    result = {"running": True}
    def _go():
        try:
            import json as _j, os as _o
            ch = _j.load(open(_os.path.join(_os.path.dirname(__file__), "..", "config", "db.json")))
            if ch.get("driver") != "mysql":
                result.update(done=False, msg="本地未使用 MySQL，无法全量同步（可切换 driver=mysql 后再同步）"); return
            cloud = _pm.connect(host=ch["cloud_host"], port=ch.get("cloud_port", 3306), user=ch["cloud_user"],
                                password=ch["cloud_password"], database=ch["cloud_database"], charset="utf8mb4")
            cur = cloud.cursor()
            s = Session()
            n = 0
            for l in s.query(Lead).all():
                cols = ["id","company","contact","title","email","website","phone","note","address","industry",
                        "province","source","score","status","send_count","is_partner","replied","email_valid","email_verified_at","created_at",
                        "pol","pod","lane","commodity","volume","last_ship_at"]
                vals = [getattr(l, c) for c in cols]
                upd = ",".join(f"`{c}`=%s" for c in cols[1:])
                cur.execute(f"INSERT INTO leads ({','.join('`'+c+'`' for c in cols)}) VALUES ({','.join(['%s']*len(cols))}) "
                            f"ON DUPLICATE KEY UPDATE {upd}", vals + vals[1:])
                n += 1
                if n % 20 == 0: cloud.commit()
            fu = s.execute(_t := __import__("sqlalchemy").text("SELECT * FROM follow_ups")).fetchall()
            for row in fu:
                d = row._mapping
                cur.execute("INSERT INTO follow_ups (id,lead_id,type,content,next_action,next_at,created_at) VALUES (%s,%s,%s,%s,%s,%s,%s) "
                            "ON DUPLICATE KEY UPDATE content=%s", (d["id"], d["lead_id"], d["type"], d["content"],
                            d["next_action"], d["next_at"], d["created_at"], d["content"]))
            cloud.commit(); s.close(); cloud.close()
            result.update(done=True, msg=f"✅ 全量同步完成：{n} 条线索 + 跟进记录已推送云端")
        except Exception as e:
            result.update(done=False, msg=f"同步失败: {str(e)[:150]}")
        finally:
            result["running"] = False
    _t5.Thread(target=_go, daemon=True).start()
    return {"ok": True, "msg": "全量同步已启动"}

# SPA 兜底路由必须最后注册
if os.path.isdir(web_dist):
    from fastapi import Request as _Req
    @app.get("/{path:path}")
    def spa_fallback(path: str, req: _Req = None):
        return _spa(path)
