#!/usr/bin/env python
"""路线C第一步：从生产库导出「无邮箱」线索 → Clay 可导入 CSV
选择优先级：已深挖仍无邮箱（有trace）> 有官网域名 > 评分高 > 早入库
用法：
  .venv/bin/python export_clay_batch.py --limit 200 --out data/clay_batch_001.csv
  .venv/bin/python export_clay_batch.py --limit 200 --out data/clay_batch_002.csv --exclude data/clay_exported_ids.txt
说明：Clay 免费版单表上限 200 行、每月 100 credits，正好一批 200。
"""
import argparse
import csv
import json
import os
import sys

import pymysql

ROOT = os.path.dirname(os.path.abspath(__file__))


def norm_domain(website: str) -> str:
    w = (website or "").strip()
    if not w:
        return ""
    w = w.replace("https://", "").replace("http://", "").split("/")[0]
    return w.lower().removeprefix("www.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--out", default="data/clay_batch_001.csv")
    ap.add_argument("--exclude", default="data/clay_exported_ids.txt",
                    help="历史已导出的 lead_id 清单（自动跳过并追加）")
    args = ap.parse_args()

    cfg = json.load(open(os.path.join(ROOT, "config", "db.json")))
    conn = pymysql.connect(host=cfg["cloud_host"], port=cfg.get("cloud_port", 3306),
                           user=cfg["cloud_user"], password=cfg["cloud_password"],
                           database=cfg["cloud_database"], charset="utf8mb4",
                           cursorclass=pymysql.cursors.DictCursor)
    cur = conn.cursor()

    cur.execute("SHOW COLUMNS FROM leads")
    cols = {r["Field"] for r in cur.fetchall()}
    has_trace = "enrich_trace" in cols

    exclude = set()
    if os.path.exists(args.exclude):
        with open(args.exclude) as f:
            exclude = {int(x) for x in f.read().split() if x.strip()}

    tried_expr = "(enrich_trace IS NOT NULL AND enrich_trace <> '')" if has_trace else "0"
    cur.execute(f"""
        SELECT id, company, website, industry, province, source, score,
               {tried_expr} AS tried
        FROM leads
        WHERE is_partner = 0 AND status NOT IN ('blacklist') AND (email IS NULL OR email = '')
        ORDER BY tried DESC, (website IS NOT NULL AND website <> '') DESC, score DESC, id ASC
        LIMIT 3000""")
    rows = [r for r in cur.fetchall() if r["id"] not in exclude][:args.limit]
    conn.close()
    if not has_trace:
        print("ℹ️ 云端库尚无 enrich_trace 列（服务器未重启新代码），跳过「已深挖优先」排序")

    os.makedirs(os.path.dirname(os.path.join(ROOT, args.out)), exist_ok=True)
    with open(os.path.join(ROOT, args.out), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["lead_id", "company_name", "company_domain", "website", "industry", "province", "country", "source"])
        for r in rows:
            w.writerow([r["id"], r["company"], norm_domain(r["website"]), r["website"] or "",
                        r["industry"] or "", r["province"] or "", "China", r["source"] or ""])

    with open(os.path.join(ROOT, args.exclude), "a") as f:
        for r in rows:
            f.write(f"{r['id']}\n")

    tried = sum(1 for r in rows if r["tried"])
    with_domain = sum(1 for r in rows if norm_domain(r["website"]))
    src = {}
    for r in rows:
        src[r["source"] or "未知"] = src.get(r["source"] or "未知", 0) + 1
    print(f"✅ 已导出 {len(rows)} 条 → {args.out}")
    print(f"   其中：本系统深挖过仍无邮箱 {tried} 条 | 有官网域名 {with_domain} 条")
    print(f"   来源分布：{src}")
    print(f"   已记录到 {args.exclude}（下次导出自动排除这批）")


if __name__ == "__main__":
    main()
