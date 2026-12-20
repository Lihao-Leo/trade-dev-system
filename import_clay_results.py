#!/usr/bin/env python
"""路线C第三步：Clay 结果 CSV → 回填生产库（SMTP校验 + 命中率报告）
CSV 要求：包含 lead_id 和 email 两列（Clay 导出会保留我们给的 lead_id 列）
用法：
  .venv/bin/python import_clay_results.py data/clay_results.csv            # 真实回填云端
  .venv/bin/python import_clay_results.py data/clay_results.csv --dry-run  # 只统计不写库
  .venv/bin/python import_clay_results.py results.csv --db local           # 回填本地库（测试用）
"""
import argparse
import csv
import io
import json
import os
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

FREE_DOMAINS = ("qq.", "163.", "126.", "gmail.", "hotmail.", "yahoo.", "foxmail.", "sina.", "outlook.")


def read_rows(path):
    raw = open(path, "rb").read()
    text = None
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            text = raw.decode(enc)
            break
        except Exception:
            continue
    if not text:
        raise SystemExit("❌ 无法识别文件编码，请另存为 UTF-8 CSV")
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise SystemExit("❌ 文件为空")
    low = {k.lower().strip(): k for k in rows[0].keys() if k}
    if "lead_id" not in low or "email" not in low:
        raise SystemExit(f"❌ CSV 缺少必需列 lead_id / email（当前列：{list(rows[0].keys())}）。\n"
                         "   Clay 导出时请保留我们提供的 lead_id 列。")
    return rows, low


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", help="Clay 导出的结果 CSV")
    ap.add_argument("--db", choices=["cloud", "local"], default="cloud")
    ap.add_argument("--dry-run", action="store_true", help="只统计不写库")
    args = ap.parse_args()

    rows, low = read_rows(args.file)
    cfg = json.load(open(os.path.join(ROOT, "config", "db.json")))
    if args.db == "cloud":
        db = dict(host=cfg["cloud_host"], port=cfg.get("cloud_port", 3306),
                  user=cfg["cloud_user"], password=cfg["cloud_password"], database=cfg["cloud_database"])
    else:
        db = dict(host=cfg["host"], port=cfg["port"], user=cfg["user"],
                  password=cfg["password"], database=cfg["database"])
    import pymysql
    conn = pymysql.connect(**db, charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor)
    cur = conn.cursor()

    from app.services.verify import verify   # 复用系统的 SMTP 校验

    stats = {"rows": len(rows), "matched": 0, "missed": 0, "empty_email": 0, "free_skipped": 0,
             "dup": 0, "valid": 0, "catchall": 0, "invalid": 0, "unknown": 0, "greylist": 0}
    today = datetime.now().strftime("%Y-%m-%d")
    updated = []

    for r in rows:
        try:
            lead_id = int(float(str(r[low["lead_id"]]).strip()))
        except Exception:
            stats["missed"] += 1
            continue
        email = str(r[low["email"]] or "").strip().lower()
        if not email:
            stats["empty_email"] += 1
            continue
        if any(d in email.split("@")[1] + "." for d in FREE_DOMAINS):
            stats["free_skipped"] += 1   # 合规规则：免费邮箱域不入库
            continue
        cur.execute("SELECT id, company FROM leads WHERE id = %s", (lead_id,))
        lead = cur.fetchone()
        if not lead:
            stats["missed"] += 1
            continue
        cur.execute("SELECT id FROM leads WHERE email = %s AND id <> %s", (email, lead_id))
        if cur.fetchone():
            stats["dup"] += 1   # 该邮箱已属于其他线索
            continue
        stats["matched"] += 1
        if args.dry_run:
            continue
        vr = verify(email)
        res = vr["result"]
        stats[res] = stats.get(res, 0) + 1
        status = "ready" if res in ("valid", "catchall") else None
        evidence = f"Clay 瀑布富化回填（{today}）· SMTP校验：{vr['detail'][:60]}"
        cur.execute(
            """UPDATE leads SET email=%s, email_valid=%s,
                   email_verified_at=%s, email_evidence=%s,
                   email_source_url=%s,
                   status=CASE WHEN %s IS NOT NULL THEN %s ELSE status END
               WHERE id=%s""",
            (email[:200], res, datetime.now().strftime("%Y-%m-%d %H:%M"),
             evidence[:500], "clay://" + email.split("@")[1][:80],
             status, status, lead_id))
        updated.append((lead_id, lead["company"][:20], email, res))

    if not args.dry_run:
        conn.commit()
    conn.close()

    hit = stats["valid"] + stats["catchall"]
    print("=" * 52)
    print(f"Clay 回填报告  {'（DRY-RUN 未写库）' if args.dry_run else ''}  目标库：{args.db}")
    print("=" * 52)
    print(f"结果行数          {stats['rows']}")
    print(f"空邮箱（Clay未命中）{stats['empty_email']}")
    print(f"免费邮箱域（跳过）  {stats['free_skipped']}")
    print(f"重复邮箱（跳过）    {stats['dup']}")
    print(f"lead_id 对不上     {stats['missed']}")
    print(f"匹配并处理         {stats['matched']}")
    print(f"  ├ ✅ valid      {stats['valid']}")
    print(f"  ├ 🟡 catchall   {stats['catchall']}")
    print(f"  ├ ❌ invalid    {stats['invalid']}")
    print(f"  ├ ❓ unknown    {stats['unknown']}")
    print(f"  └ ⏳ greylist   {stats['greylist']}")
    if stats["matched"]:
        print(f"\n💡 命中率（可触达/匹配数）：{hit}/{stats['matched']} = {hit * 100 // stats['matched']}%"
              f"    （占导出 200 条：{hit}%）")
    if not args.dry_run and updated:
        print("\n最近回填示例（前10条）：")
        for lid, comp, email, res in updated[:10]:
            print(f"  [{res:8}] {comp} ← {email}")


if __name__ == "__main__":
    main()
