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
    phone = Column(String(100))
    address = Column(String(200))
    note = Column(String(200))
    is_partner = Column(Integer, default=0)   # 1=已合作客户(不发送开发信)
    replied = Column(Integer, default=0)      # 客户已回复
    website = Column(String(200))
    industry = Column(String(50))
    province = Column(String(30))
    source = Column(String(50))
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
