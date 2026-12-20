from sqlalchemy import Column, Integer, String, Float, DateTime, Text, Boolean
from sqlalchemy.orm import declarative_base
from datetime import datetime
Base = declarative_base()

class Lead(Base):
    __tablename__ = "leads"
    id = Column(Integer, primary_key=True)
    company = Column(String(200), nullable=False)
    contact = Column(String(100))
    title = Column(String(100))
    email = Column(String(200))
    email_valid = Column(String(20))
    email_verified_at = Column(String(30))
    email_source_url = Column(String(300), default="")   # 邮箱证据链：来源页面URL
    email_evidence = Column(String(500), default="")     # 邮箱证据链：原文片段
    enrich_trace = Column(Text)                          # Agent深挖轨迹（JSON数组）
    phone = Column(String(100))
    address = Column(String(200))
    note = Column(String(200))
    is_partner = Column(Integer, default=0)   # 1=已合作客户(不发送开发信)
    replied = Column(Integer, default=0)      # 客户已回复
    website = Column(String(200))
    industry = Column(String(50))
    province = Column(String(30))
    source = Column(String(50))
    pol = Column(String(60), default="")            # 起运港/地（提单数据/询盘）
    pod = Column(String(60), default="")            # 目的港/地
    lane = Column(String(120), default="")          # 航线，如 China→Greece / CNSHA→DEHAM
    commodity = Column(String(100), default="")     # 商品类型（提单货描归纳）
    volume = Column(String(60), default="")         # 出运量描述，如 40HQ*10/月、90天12票
    last_ship_at = Column(String(30), default="")   # 最近出运/询盘日期 YYYY-MM-DD
    score = Column(Float, default=0)
    status = Column(String(20), default="new")  # new/copying/ready/blacklist
    send_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.now)

class Copy(Base):
    __tablename__ = "copies"
    id = Column(Integer, primary_key=True)
    lead_id = Column(Integer)
    subject = Column(String(200))
    body = Column(Text)
    status = Column(String(20), default="pending")  # pending/confirmed/rejected
    created_at = Column(DateTime, default=datetime.now)

class CollectTask(Base):
    __tablename__ = "task_log"
    id = Column(Integer, primary_key=True)
    channel = Column(String(50))
    keyword = Column(String(200))
    status = Column(String(20), default="running")  # running/done/failed/breaker
    new_leads = Column(Integer, default=0)
    msg = Column(String(500))
    created_at = Column(DateTime, default=datetime.now)

class ChannelCfg(Base):
    __tablename__ = "channel_cfg"
    id = Column(Integer, primary_key=True)
    name = Column(String(50), unique=True)
    fetcher = Column(String(20))      # http / playwright / api
    parser = Column(String(20))       # rules / llm / hybrid
    interval = Column(Integer)        # 抓取间隔秒
    daily_cap = Column(Integer)
    enabled = Column(Boolean, default=True)
    breaker = Column(Boolean, default=False)  # 熔断状态
    today_count = Column(Integer, default=0)

class PromptTpl(Base):
    __tablename__ = "prompt_templates"
    id = Column(Integer, primary_key=True)
    name = Column(String(100), default="外贸开发信模板")
    scene = Column(String(50), default="通用触达")   # 适用场景
    system = Column(Text)
    user_template = Column(Text)
    selling_points = Column(Text)
    cta_exit_url = Column(String(200), default="https://www.shafob.cn/")      # 出口落地页
    cta_import_url = Column(String(200), default="https://www.import-580.cn/") # 进口落地页
    track_base = Column(String(200), default="")                               # 追踪域名(部署后改正式域名)
    is_active = Column(Boolean, default=False)
    updated_at = Column(DateTime, default=datetime.now)

class SendLog(Base):
    __tablename__ = "send_log"
    id = Column(Integer, primary_key=True)
    lead_id = Column(Integer)
    copy_id = Column(Integer)
    subject = Column(String(200))
    status = Column(String(20), default="sent")  # sent/open/reply/bounce
    sent_at = Column(DateTime, default=datetime.now)

class AdminUser(Base):
    __tablename__ = "admin_users"
    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True)
    password_hash = Column(String(200))
    created_at = Column(DateTime, default=datetime.now)

class FollowUp(Base):
    __tablename__ = "follow_ups"
    id = Column(Integer, primary_key=True)
    lead_id = Column(Integer)
    type = Column(String(20), default="跟进")   # 回复/电话/微信/拜访/邮件/备注
    content = Column(Text)
    next_action = Column(String(200))
    next_at = Column(String(30))
    created_at = Column(DateTime, default=datetime.now)

class EmailEvent(Base):
    __tablename__ = "email_events"
    id = Column(Integer, primary_key=True)
    send_log_id = Column(Integer)
    lead_id = Column(Integer)
    event = Column(String(20))   # open / click / click_exit / click_import
    detail = Column(String(200))
    created_at = Column(DateTime, default=datetime.now)

class SuppressionList(Base):
    """触达抑制列表：退订/投诉/硬退信的邮箱，发送前强制过滤"""
    __tablename__ = "suppression_list"
    id = Column(Integer, primary_key=True)
    email = Column(String(200), unique=True)
    reason = Column(String(30))   # unsubscribe / bounce / complaint / manual
    created_at = Column(DateTime, default=datetime.now)

class InboundMail(Base):
    """回信工作台：IMAP 收信 → LLM 分类 → 草稿/动作"""
    __tablename__ = "inbound_mails"
    id = Column(Integer, primary_key=True)
    msg_id = Column(String(250), default="")     # Message-ID 去重
    from_email = Column(String(200))
    from_name = Column(String(100))
    subject = Column(String(300))
    snippet = Column(Text)                        # 正文前2000字
    classification = Column(String(20))           # inquiry/unsubscribe/auto/noise
    intent = Column(String(300))                  # LLM 摘要
    lead_id = Column(Integer)
    draft_reply = Column(Text)                    # JSON: {"subject","body"}
    status = Column(String(20), default="pending")  # pending/done/ignored
    created_at = Column(DateTime, default=datetime.now)

class SysKv(Base):
    """系统键值：调度器游标（last_autopilot_run / last_imap_sync 等）"""
    __tablename__ = "sys_kv"
    key = Column(String(50), primary_key=True)
    value = Column(String(200), default="")

class LaneIntel(Base):
    """航线情报池：货运全球网(GLA)询盘等需求信号（无公司名也留存，供航线狙击）
    与 leads 的区别：这里是"有人在走这条航线/询这个价"的需求情报，不一定是可触达线索
    """
    __tablename__ = "lane_intel"
    id = Column(Integer, primary_key=True)
    mode = Column(String(20), default="")           # SEA / AIR / RAIL…
    pol_country = Column(String(60), default="")    # 起运国/地
    pod_country = Column(String(60), default="")    # 目的国/地
    pol_port = Column(String(60), default="")       # 正文解析出的具体起运港（可能有）
    pod_port = Column(String(60), default="")
    lane = Column(String(120), default="")          # pol_country→pod_country
    commodity = Column(String(150), default="")     # 货描归纳（Cargo: …）
    volume = Column(String(80), default="")         # 箱量描述（1*40HC …）
    hs_code = Column(String(20), default="")        # HS编码（如有）
    is_china_origin = Column(Integer, default=0)    # 1=中国起运（润衡可直接承运的询盘）
    post_date = Column(String(30), default="")
    valid_until = Column(String(30), default="")
    raw_text = Column(Text)                         # 询盘原文（完整保留）
    fingerprint = Column(String(40), index=True)    # 去重指纹 md5
    source = Column(String(50), default="货运全球网")
    created_at = Column(DateTime, default=datetime.now)
