"""每日自动驾驶：定时流水线（深挖 → 校验 → 生成文案草稿）+ IMAP 定期扫描
原则：自动驾驶只负责把漏斗喂满（产出「可发信线索」和「待确认文案草稿」），
真实发送始终保留人工确认（一期合规规则）。
配置存 config/.env.json：AP_ENABLED / AP_TIME / AP_ENRICH_LIMIT / AP_VERIFY_LIMIT / AP_COPY_LIMIT / IMAP_SCAN_INTERVAL
"""
import json
import os
import threading
import time as _time
from datetime import datetime

_thread_started = False
_last_scan_ts = 0.0
_pipeline_lock = threading.Lock()

DEFAULTS = {"AP_ENABLED": False, "AP_TIME": "09:00", "AP_ENRICH_LIMIT": 30,
            "AP_VERIFY_LIMIT": 30, "AP_COPY_LIMIT": 30, "IMAP_SCAN_INTERVAL": 600}

_ENV_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "config", ".env.json")


def _cfg() -> dict:
    cfg = json.load(open(_ENV_PATH)) if os.path.exists(_ENV_PATH) else {}
    out = dict(DEFAULTS)
    for k in DEFAULTS:
        if k in cfg:
            out[k] = cfg[k]
    out["AP_ENABLED"] = bool(out["AP_ENABLED"])
    out["AP_TIME"] = str(out["AP_TIME"])[:5]
    for k in ("AP_ENRICH_LIMIT", "AP_VERIFY_LIMIT", "AP_COPY_LIMIT", "IMAP_SCAN_INTERVAL"):
        out[k] = max(1, int(out[k] or 1))
    return out


def cfg_public() -> dict:
    return _cfg()


def save_cfg(update: dict):
    cfg = json.load(open(_ENV_PATH)) if os.path.exists(_ENV_PATH) else {}
    for k in DEFAULTS:
        if k in update:
            cfg[k] = update[k]
    fd = os.open(_ENV_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def is_busy() -> bool:
    from app.services import batch_worker as bw
    return bool(bw.status()["running"])


def run_pipeline(enrich_limit=None, verify_limit=None, copy_limit=None):
    """同步执行流水线（阻塞调用线程）；调度器与 run-once 接口共用"""
    from app.db import Session
    from app.models.models import Copy, Lead, SysKv
    from app.services import batch_worker as bw
    if not _pipeline_lock.acquire(blocking=False):
        return False, "已有流水线在执行"
    started = False
    try:
        c = _cfg()
        with bw._REG:
            bw._state.update(kind="autopilot", running=True, done=0, total=0,
                             current="自动驾驶流水线", found=0, msg="执行中")
        started = True
        logs = []
        bw._enrich_job(enrich_limit or c["AP_ENRICH_LIMIT"])
        logs.append(f"深挖 {bw._state['total']} 条 · 新增可触达 {bw._state['found']} 条")
        bw._verify_job(verify_limit or c["AP_VERIFY_LIMIT"])
        logs.append(f"校验 {bw._state['total']} 条")
        # 为「可发信且无待办文案」的线索生成草稿（复用文案生成接口，模板兜底+LLM）
        s = Session()
        ids = []
        for l in s.query(Lead).filter(Lead.status == "ready", Lead.is_partner == 0).all():
            has_open = s.query(Copy).filter(Copy.lead_id == l.id,
                                            Copy.status.in_(("pending", "confirmed"))).count()
            if not has_open:
                ids.append(l.id)
        s.close()
        ids = ids[:copy_limit or c["AP_COPY_LIMIT"]]
        if ids:
            from app.main import GenReq2, generate_v2   # 函数内导入避免循环依赖
            r = generate_v2(GenReq2(lead_ids=ids))
            logs.append(f"文案草稿 {r.get('generated', 0)} 条（待人工确认）")
        else:
            logs.append("无待生成文案的可发信线索")
        # 游标：今日已跑
        s = Session()
        kv = s.get(SysKv, "last_autopilot_run")
        if not kv:
            kv = SysKv(key="last_autopilot_run")
            s.add(kv)
        kv.value = datetime.now().strftime("%Y-%m-%d")
        s.commit()
        s.close()
        msg = "；".join(logs)
        with bw._REG:
            bw._state.update(running=False, msg=msg[:300], kind="", current="")
        return True, msg
    except Exception as e:
        with bw._REG:
            bw._state.update(running=False, msg=f"流水线异常: {str(e)[:150]}", kind="", current="")
        return False, str(e)[:150]
    finally:
        if started:
            pass
        _pipeline_lock.release()


def start_scheduler():
    """启动常驻调度线程（进程内，每 60s 醒一次；无新依赖）"""
    global _thread_started
    if _thread_started:
        return
    _thread_started = True
    threading.Thread(target=_loop, daemon=True).start()


def _loop():
    global _last_scan_ts
    while True:
        try:
            c = _cfg()
            now = datetime.now()
            if c["AP_ENABLED"]:
                from app.db import Session
                from app.models.models import SysKv
                s = Session()
                kv = s.get(SysKv, "last_autopilot_run")
                already = bool(kv and kv.value == now.strftime("%Y-%m-%d"))
                s.close()
                if not already and now.strftime("%H:%M") >= c["AP_TIME"]:
                    run_pipeline()
                if _time.time() - _last_scan_ts > c["IMAP_SCAN_INTERVAL"]:
                    _last_scan_ts = _time.time()
                    from app.services import inbound
                    if inbound._cfg()["enabled"]:
                        inbound.scan()
        except Exception:
            pass
        _time.sleep(60)
