#!/usr/bin/env bash
# ============================================================
# 一键部署：本地代码 → 云服务器 124.222.168.42（接管 8000 端口旧服务）
# 用法：  bash deploy/deploy.sh              # 默认 root@124.222.168.42
#         bash deploy/deploy.sh root@x.x.x.x # 指定其他目标
# 前置：  本机 rsync + ssh 可达；服务器 MySQL 里已有 trade_dev 库
# 流程：  同步代码 → 备份数据库 → 重建 venv → 校正配置 → systemd 接管 8000 → 验证
# ============================================================
set -euo pipefail
SERVER="${1:-root@124.222.168.42}"
APP_DIR="/opt/trade-dev"
DB_USER="trade_dev"
DB_PASS="8NpPbKaJGHmePW86"
DB_NAME="trade_dev"
PORT=8000

echo "==> [1/6] 同步代码到 $SERVER:$APP_DIR （排除本地环境/缓存/数据）"
rsync -avz --delete \
  --exclude ".venv/" --exclude "node_modules/" --exclude "__pycache__/" \
  --exclude "data/*.png" --exclude "data/backend.log" --exclude "data/leads.db" \
  --exclude "data/clay_*.csv" --exclude "data/clay_exported_ids.txt" \
  --exclude ".DS_Store" --exclude ".git/" --exclude "diagrams/" \
  ./ "$SERVER:$APP_DIR/"

echo "==> [2/6] 服务器端：备份数据库（生产 2.1 万线索，动库前必备份）"
ssh "$SERVER" "mkdir -p /root/backups && mysqldump -u$DB_USER -p$DB_PASS $DB_NAME 2>/dev/null | gzip > /root/backups/${DB_NAME}_\$(date +%Y%m%d_%H%M%S).sql.gz && ls -lh /root/backups/ | tail -1"

echo "==> [3/6] 服务器端：重建 Python 环境并安装依赖"
ssh "$SERVER" bash -s <<REMOTE
set -euo pipefail
cd $APP_DIR
PY=\$(command -v python3.12 || command -v python3.11 || command -v python3.10 || command -v python3)
\$PY -c 'import sys; assert sys.version_info >= (3,9), "❌ 需要 Python ≥ 3.9，当前: "+sys.version'
echo "使用 Python: \$(\$PY --version)"
rm -rf .venv && \$PY -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
echo "✅ 依赖安装完成"
REMOTE

echo "==> [4/6] 服务器端：校正配置（db.json 指向服务器本地 MySQL）"
ssh "$SERVER" "cd $APP_DIR && .venv/bin/python -c \"
import json
cfg = json.load(open('config/db.json'))
cfg.update({'driver':'mysql','host':'127.0.0.1','port':3306,'user':'$DB_USER','password':'$DB_PASS','database':'$DB_NAME'})
json.dump(cfg, open('config/db.json','w'), ensure_ascii=False, indent=2)
print('✅ db.json 已指向 127.0.0.1 / $DB_NAME')
\""

echo "==> [5/6] 服务器端：安装 systemd 服务并接管端口 $PORT"
ssh "$SERVER" bash -s <<REMOTE
set -euo pipefail
cat > /etc/systemd/system/trade-dev.service <<'UNIT'
[Unit]
Description=润衡外贸客户开发系统 (FastAPI)
After=network.target

[Service]
Type=simple
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port $PORT
Restart=always
RestartSec=3
Environment=TZ=Asia/Shanghai

[Install]
WantedBy=multi-user.target
UNIT
timedatectl set-timezone Asia/Shanghai 2>/dev/null || true
systemctl daemon-reload
echo "当前占用 $PORT 端口的进程："
ss -ltnp | grep ":$PORT " || echo "（无）"
pkill -f "uvicorn app.main" 2>/dev/null || true
pkill -f "python.*main:app" 2>/dev/null || true
sleep 2
systemctl enable --now trade-dev
sleep 8
systemctl --no-pager -l status trade-dev | head -8
echo "--- 健康检查 ---"
curl -s http://127.0.0.1:$PORT/api/health && echo " ✅ 服务已启动"
REMOTE

echo "==> [6/6] 外部验证（迁移列 / 页面 / 关键接口）"
sleep 2
echo -n "健康检查:  "; curl -s -m 6 "http://124.222.168.42:$PORT/api/health" && echo
echo -n "SPA 首页:  "; curl -s -o /dev/null -w "%{http_code}" -m 6 "http://124.222.168.42:$PORT/" && echo " (200=正常)"
echo -n "新列迁移:  "
ssh "$SERVER" "mysql -u$DB_USER -p$DB_PASS $DB_NAME -N -e \"SHOW COLUMNS FROM leads LIKE 'enrich_trace'\" 2>/dev/null | awk '{print \$1}' | grep -q enrich_trace && echo '✅ enrich_trace 列已自动迁移' || echo '❌ 迁移列缺失，看日志: journalctl -u trade-dev -n 50'"
echo ""
echo "🎉 部署完成 → http://124.222.168.42:$PORT"
echo "   日志: ssh $SERVER journalctl -u trade-dev -f"
echo "   回滚: ssh $SERVER 'mysql -u$DB_USER -p$DB_PASS $DB_NAME < /root/backups/最新备份.sql.gz'（先 gunzip）"
