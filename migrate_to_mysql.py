"""SQLite → MySQL 数据迁移（幂等：目标表有数据则跳过该表）"""
import sqlite3
from app.db import engine as mysql_engine, _cfg
from app.models.models import Base, Lead, Copy, CollectTask, ChannelCfg, PromptTpl, SendLog, AdminUser

assert _cfg.get("driver") == "mysql", "请先在 config/db.json 配置 mysql"
Base.metadata.create_all(mysql_engine)
src = sqlite3.connect(_cfg.get("sqlite_path", "data/leads.db"))
src.row_factory = sqlite3.Row
dst = mysql_engine.raw_connection()
tables = ["admin_users", "channel_cfg", "prompt_templates", "leads", "copies", "task_log", "send_log"]
cur = dst.cursor()
for t in tables:
    rows = [dict(r) for r in src.execute(f"SELECT * FROM {t}")]
    cur.execute(f"SELECT COUNT(*) FROM {t}"); cnt = cur.fetchone()[0]
    if cnt > 0:
        print(f"跳过 {t}（目标已有 {cnt} 行）"); continue
    if not rows:
        print(f"跳过 {t}（源无数据）"); continue
    cols = list(rows[0].keys())
    placeholders = ",".join(["%s"] * len(cols))
    for r in rows:
        vals = [r[c] for c in cols]
        col_sql = ",".join("`" + c + "`" for c in cols)
        cur.execute(f"INSERT INTO {t} ({col_sql}) VALUES ({placeholders})", vals)
    dst.commit()
    print(f"迁移 {t}: {len(rows)} 行 ✓")
dst.close(); src.close()
print("迁移完成")
