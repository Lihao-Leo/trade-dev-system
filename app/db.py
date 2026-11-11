import os, json
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def _load_db_cfg():
    p = os.path.join(_BASE, "config", "db.json")
    if os.path.exists(p):
        try: return json.load(open(p))
        except Exception: pass
    return {"driver": "sqlite", "sqlite_path": "data/leads.db"}

_cfg = _load_db_cfg()
if _cfg.get("driver") == "mysql":
    _url = f"mysql+pymysql://{_cfg['user']}:{_cfg['password']}@{_cfg['host']}:{_cfg['port']}/{_cfg['database']}?charset=utf8mb4"
    engine = create_engine(_url, pool_pre_ping=True, pool_recycle=3600, pool_size=10, max_overflow=20)
else:
    os.makedirs("data", exist_ok=True)
    engine = create_engine(f"sqlite:///{_cfg.get('sqlite_path', 'data/leads.db')}", connect_args={"check_same_thread": False})

Session = sessionmaker(bind=engine)

def get_db():
    s = Session()
    try: yield s
    finally: s.close()
