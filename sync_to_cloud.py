"""本地MySQL → 云MySQL 全量同步（幂等：先建表，有数据则跳过）
云数据库凭据从 config/db.json 的 cloud_* 字段读取（该文件不入库，见 .gitignore）
"""
import json, os, pymysql
from app.models.models import Base, Lead, Copy, CollectTask, ChannelCfg, PromptTpl, SendLog, AdminUser
from sqlalchemy import create_engine
from sqlalchemy import text
from app.db import Session as LocalSession

_cfg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "db.json")
_cfg = json.load(open(_cfg_path, encoding="utf-8"))
CLOUD = dict(host=_cfg["cloud_host"], port=_cfg["cloud_port"], user=_cfg["cloud_user"], password=_cfg["cloud_password"], database=_cfg["cloud_database"], charset="utf8mb4")
cloud_raw = pymysql.connect(**CLOUD)
cur = cloud_raw.cursor()

# MySQL 5.6 不支持 ADD COLUMN IF NOT EXISTS，直接用 SQLAlchemy 建表（checkfirst）
cloud_engine = create_engine(f"mysql+pymysql://{CLOUD['user']}:{CLOUD['password']}@{CLOUD['host']}:{CLOUD['port']}/{CLOUD['database']}?charset=utf8mb4")
Base.metadata.create_all(cloud_engine)
print("✓ 云端表结构就绪")

local = LocalSession()
tables = ["admin_users", "channel_cfg", "prompt_templates", "leads", "copies", "task_log", "send_log", "follow_ups", "email_events"]
for t in tables:
    cur.execute(f"SELECT COUNT(*) FROM `{t}`")
    cnt = cur.fetchone()[0]
    if cnt > 0:
        print(f"跳过 {t}（云端已有 {cnt} 行）")
        continue
    rows = [dict(r._mapping) for r in local.execute(text(f"SELECT * FROM `{t}`"))]
    if not rows:
        print(f"跳过 {t}（本地无数据）")
        continue
    cols = list(rows[0].keys())
    col_sql = ",".join(f"`{c}`" for c in cols)
    ph = ",".join(["%s"] * len(cols))
    for r in rows:
        vals = [r[c] for c in cols]
        cur.execute(f"INSERT INTO `{t}` ({col_sql}) VALUES ({ph})", vals)
    cloud_raw.commit()
    print(f"✓ {t}: {len(rows)} 行")
local.close()
cur.execute("SELECT (SELECT COUNT(*) FROM leads), (SELECT COUNT(*) FROM copies), (SELECT COUNT(*) FROM prompt_templates), (SELECT COUNT(*) FROM admin_users)")
print("云端统计 [leads, copies, 模板, 账号]:", cur.fetchone())
cloud_raw.close()
