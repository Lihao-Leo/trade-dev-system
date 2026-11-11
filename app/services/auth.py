"""后管账号密码登录：PBKDF2 哈希 + HMAC token（无新依赖）"""
import os, json, hmac, hashlib, secrets, time
from app.db import Session
from app.models.models import AdminUser

CFG = os.path.join(os.path.dirname(__file__), "..", "..", "config", ".env.json")
def _secret():
    cfg = json.load(open(CFG)) if os.path.exists(CFG) else {}
    if "AUTH_SECRET" not in cfg:
        cfg["AUTH_SECRET"] = secrets.token_hex(32)
        fd = os.open(CFG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: json.dump(cfg, f, ensure_ascii=False, indent=2)
    return cfg["AUTH_SECRET"]

def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 100_000).hex()
    return f"{salt}${h}"

def check_pw(pw, stored):
    try:
        salt, _ = stored.split("$", 1)
        return hmac.compare_digest(hash_pw(pw, salt), stored)
    except Exception:
        return False

def ensure_default_admin():
    """首次启动创建默认账号 admin / 密码见启动日志（随机生成，存 config/.env.json）"""
    s = Session()
    if s.query(AdminUser).count() == 0:
        pw = secrets.token_urlsafe(9)
        s.add(AdminUser(username="admin", password_hash=hash_pw(pw)))
        s.commit()
        cfg = json.load(open(CFG)) if os.path.exists(CFG) else {}
        cfg["ADMIN_INIT_PASSWORD"] = pw
        fd = os.open(CFG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: json.dump(cfg, f, ensure_ascii=False, indent=2)
    s.close()

def verify_user(username, password):
    s = Session()
    u = s.query(AdminUser).filter(AdminUser.username == username).first()
    s.close()
    if u and check_pw(password, u.password_hash):
        return True
    return False

def make_token(username):
    payload = f"{username}|{int(time.time())}"
    sig = hmac.new(_secret().encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}|{sig}"

def parse_token(token):
    try:
        parts = token.split("|")
        if len(parts) != 3: return None
        payload = "|".join(parts[:2])
        sig = hmac.new(_secret().encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, parts[2]): return None
        username, ts = parts[0], int(parts[1])
        if time.time() - ts > 7 * 86400: return None   # 7天有效期
        return username
    except Exception:
        return None

def change_password(username, old, new):
    if not verify_user(username, old): return False
    s = Session()
    u = s.query(AdminUser).filter(AdminUser.username == username).first()
    u.password_hash = hash_pw(new)
    s.commit(); s.close()
    return True
