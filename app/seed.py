"""演示种子数据：用于前端交互验收"""
def run():
    from app.db import engine, Session
    from app.models.models import Lead, Copy, CollectTask, ChannelCfg
    Base = None
    from app.models.models import Base
    Base.metadata.create_all(engine)
    s = Session()
    if s.query(Lead).count() == 0:
        industries = ["机械设备","纺织服装","电子元器件","五金工具","汽配","家居用品","LED照明","包装材料"]
        provinces = ["江苏","浙江","广东","山东","上海","安徽","福建","河北"]
        sources = ["探迹","政采网","跨境魔方","企业名录","招投标"]
        names = ["王强","李敏","张伟","陈静","刘洋","赵磊","孙丽","周涛","吴杰","郑爽"]
        titles = ["外贸经理","总经理","海外销售","采购经理","外贸业务员","出口部主管"]
        domains = ["machinery.cn","textile.com","ele-tech.cn","hardware.com","autoparts.cn","homegoods.com","led-tech.cn","pack.cn"]
        for i in range(42):
            ind = industries[i%8]
            lead = Lead(
                company=f"{provinces[i%8]}{['宏远','天成','华信','瑞泰','金鹏','海达','众合','锐锋'][i%8]}{ind}有限公司",
                contact=names[i%10], title=titles[i%6],
                email=f"{names[i%10].lower()}{i}@{domains[i%8]}",
                industry=ind, province=provinces[i%8], source=sources[i%5],
                score=round(60+((i*37)%40)*0.9,1),
                status=["new","new","copying","ready","new"][i%5],
            )
            s.add(lead)
        s.commit()
        for lead in s.query(Lead).filter(Lead.status=="copying").limit(4):
            s.add(Copy(lead_id=lead.id, subject=f"Partnership offer for {lead.company[:8]} export logistics",
                       body=f"Dear {lead.contact},\n\nI noticed that {lead.company} exports {lead.industry} products. As a Class-A international freight forwarder based in Shanghai, we offer stable sea/air space and competitive rates on your main lanes.\n\nIf you prefer not to receive such emails, reply with UNSUBSCRIBE.\n\nBest regards,\n上海润衡国际物流",
                       status="pending"))
        s.add_all([
            CollectTask(channel="探迹", keyword="机械设备 外贸", status="done", new_leads=26, msg="探迹拓客搜索导出，耗时8分12秒"),
            CollectTask(channel="政采网", keyword="国际货运代理 中标", status="done", new_leads=6, msg="抓取中标公告12条，LLM解析4条正文"),
            CollectTask(channel="招投标", keyword="site:ccgp.gov.cn 货运", status="breaker", new_leads=0, msg="连续3次频控429，今日熔断，明日自动恢复"),
            CollectTask(channel="企业名录", keyword="江苏 机械", status="failed", new_leads=2, msg="列表页选择器失效，已走LLM兜底"),
        ])
        s.add_all([
            ChannelCfg(name="探迹", fetcher="playwright", parser="rules", interval=10, daily_cap=500, today_count=26),
            ChannelCfg(name="政采网", fetcher="http", parser="hybrid", interval=25, daily_cap=120, today_count=6),
            ChannelCfg(name="招投标", fetcher="http", parser="hybrid", interval=30, daily_cap=60, today_count=0, breaker=True),
            ChannelCfg(name="企业名录", fetcher="http", parser="rules", interval=15, daily_cap=300, today_count=2),
            ChannelCfg(name="跨境魔方", fetcher="api", parser="api", interval=0, daily_cap=200, today_count=0),
            ChannelCfg(name="搜索发现", fetcher="http", parser="rules", interval=0, daily_cap=100, today_count=0),
            ChannelCfg(name="货运展会", fetcher="http", parser="rules", interval=30, daily_cap=200, today_count=0),
            ChannelCfg(name="货运全球网", fetcher="playwright", parser="hybrid", interval=30, daily_cap=200, today_count=0),
            ChannelCfg(name="提单数据", fetcher="api", parser="api", interval=0, daily_cap=100, today_count=0),
        ])
        s.commit()
        print("seeded:", s.query(Lead).count(), "leads")
    s.close()
