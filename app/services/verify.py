"""邮箱有效性校验（不实际发送邮件）
① 语法 → ② MX → ③ SMTP RCPT TO 握手（只询问不投递）→ ④ catch-all 对照
结果分级：valid(有效) / catchall(服务器全收，存疑) / invalid(无效) / unknown(无法判定)
"""
import re, smtplib, socket, dns.resolver, dns.exception
from email.utils import parseaddr

DISPOSABLE = re.compile(r"@(mailinator|tempmail|10minutemail|guerrillamail|yopmail)", re.I)
FREE = re.compile(r"@(qq|163|126|gmail|hotmail|yahoo|foxmail|sina|outlook)\.", re.I)

def check_syntax(email):
    ok = "@" in email and re.match(r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$", email)
    return bool(ok)

def check_mx(domain):
    try:
        records = dns.resolver.resolve(domain, "MX")
        return str(sorted(records, key=lambda r: r.preference)[0].exchange).rstrip(".")
    except Exception:
        return None

def smtp_rcpt(email, mx_host, hello_domain="ruiheng-freight.cn", timeout=15):
    """RCPT TO 握手：只询问地址是否存在，绝不进入 DATA 发送阶段"""
    try:
        with smtplib.SMTP(timeout=timeout) as s:
            s.connect(mx_host, 25)
            s.helo(hello_domain)
            code, _ = s.ehlo(hello_domain)
            if code >= 400: return "unknown"
            s.mail(f"verify@{hello_domain}")
            code, msg = s.rcpt(email)
            msg = msg.decode(errors="ignore") if isinstance(msg, bytes) else str(msg)
            if 250 <= code < 260: return "valid"
            if code in (550, 551, 553): return "invalid"
            if code in (450, 451, 452): return "greylist"   # 灰名单，稍后重试
            return "unknown"
    except (smtplib.SMTPServerDisconnected, socket.timeout):
        return "blocked"     # 服务器拒绝探测（反爬）
    except Exception:
        return "unknown"

def is_catchall(domain, mx_host):
    """对照实验：给同域名发一个随机地址，若也接受=catch-all 域（任何地址都显示有效）"""
    r = smtp_rcpt(f"zz-probe-{int(__import__('time').time())}@{domain}", mx_host)
    return r in ("valid",)

def verify(email):
    email = email.strip().lower()
    r = {"email": email, "syntax": False, "mx": False, "smtp": "skip", "catchall": False, "result": "invalid", "detail": ""}
    if DISPOSABLE.search(email):
        r["result"] = "invalid"; r["detail"] = "一次性邮箱域名"; return r
    if FREE.search(email):
        r["result"] = "free"; r["detail"] = "免费邮箱域（合规规则禁用）"; return r
    r["syntax"] = check_syntax(email)
    if not r["syntax"]:
        r["detail"] = "语法错误"; return r
    local, domain = email.split("@", 1)
    mx = check_mx(domain)
    if not mx:
        r["detail"] = f"{domain} 无 MX 记录（无法收信）"; return r
    r["mx"] = True
    code = smtp_rcpt(email, mx)
    r["smtp"] = code
    if code == "valid":
        if is_catchall(domain, mx):
            r["catchall"] = True
            r["result"] = "catchall"
            r["detail"] = "服务器对任意地址都接受（catch-all），真实性存疑"
        else:
            r["result"] = "valid"
            r["detail"] = "SMTP 握手确认地址存在"
    elif code == "invalid":
        r["result"] = "invalid"; r["detail"] = "邮件服务器明确拒绝该地址"
    elif code == "greylist":
        r["result"] = "greylist"; r["detail"] = "灰名单（稍后重试可判定）"
    elif code == "blocked":
        r["result"] = "unknown"; r["detail"] = "服务器禁止探测（大厂常见，如Gmail/QQ）"
    else:
        r["result"] = "unknown"; r["detail"] = "无法判定（超时或响应异常）"
    return r
