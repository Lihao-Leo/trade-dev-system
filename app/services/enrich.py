"""企业深挖：给一个公司名 → 官网/邮箱/电话/地址/工商信息
链路：免费搜索(ddgs多后端) → 抓取Top结果页 → 正则抽取 → （配了DeepSeek则LLM结构化）
"""
import re, json
import requests
from app.services.email_finder import EMAIL, FREE, _env, from_website

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15) AppleWebKit/537.36"}
PHONE = re.compile(r"(?:021|0\d{2,3})[-\s]?\d{7,8}|1[3-9]\d{9}|400[-\s]?\d{3}[-\s]?\d{4}")

def _search(company, extra=""):
    """搜索：已配 Serper Key 直接走谷歌（快且质量高）；否则免费 ddgs 兜底"""
    q = f'"{company}" {extra}'.strip()
    out = []
    key = _env("SERPER_API_KEY")
    if key:
        try:
            r = requests.post("https://google.serper.dev/search",
                              headers={"X-API-KEY": key, "Content-Type": "application/json"},
                              json={"q": q, "num": 8}, timeout=10)
            out = [(h.get("title", ""), h.get("link", ""), h.get("body", "")) for h in r.json().get("organic", [])]
        except Exception:
            pass
    if not out:
        try:
            from ddgs import DDGS
            with DDGS() as d:
                for backend in ("bing", "google"):
                    try:
                        for h in d.text(q, backend=backend, max_results=8):
                            out.append((h.get("title", ""), h.get("href", ""), h.get("body", "")))
                    except Exception:
                        continue
                    if out: break
        except ImportError:
            pass
    if False:
        key = _env("SERPER_API_KEY")
        if key:
            try:
                r = requests.post("https://google.serper.dev/search",
                                  headers={"X-API-KEY": key}, json={"q": f'"{company}"', "num": 8}, timeout=10)
                out = [(x.get("title", ""), x.get("link", ""), x.get("snippet", "")) for x in r.json().get("organic", [])]
            except Exception:
                pass
    return out

def enrich(company):
    result = {"company": company, "website": "", "emails": [], "phones": [], "address": "",
              "source_urls": [], "raw": ""}
    hits = _search(company)
    site_hits = _search(company, "官网")   # 官网专项查询
    if not hits and not site_hits:
        result["msg"] = "免费搜索无结果（可配 Serper Key 增加谷歌源）"
        return result
    # 官网判定：标题/摘要含公司名的前2个非平台域名（排除 b2b 平台）
    BAD = re.compile(r"(b2b|qcc|qichacha|tianyancha|aiqicha|qixin|11467|dnbcha|shabi|qichamao|tianqi|alibaba|1688|made-in-china|bilibili|zhihu|baike\.baidu|weixin|douyin|job|zhaopin|liepin|amap|baidu|steamcommunity|17track|chubenzh|edu|github|wikipedia)", re.I)
    own_site = ""
    for t, u, s in (site_hits + hits):
        d = re.match(r"https?://([^/]+)", u)
        if d and not BAD.search(u) and company[:4] in (t + s):
            own_site = d.group(1); break
    result["website"] = own_site
    texts = []
    for t, u, s in hits[:8]:
        texts.append(f"{t} {s}")
        result["source_urls"].append(u)
    # 抓官网首页 + 联系页
    if own_site:
        for path in ("", "/contact", "/contact-us", "/about"):
            try:
                r = requests.get(f"https://{own_site}{path}", timeout=8, headers=UA, verify=False)
                if r.status_code == 200 and len(r.text) > 500:
                    texts.append(r.text)
                    if path == "": break
            except Exception:
                try:
                    r = requests.get(f"http://{own_site}{path}", timeout=8, headers=UA)
                    if r.status_code == 200: texts.append(r.text)
                except Exception: pass
    blob = " ".join(texts)[:20000]
    web_domain = (result["website"] or "").replace("www.", "")
    for e in EMAIL.findall(blob):
        el = e.lower()
        if FREE.search(el): continue
        # 质量过滤1：邮箱域名须与官网域名一致（防止搜到无关第三方邮箱）
        if web_domain and web_domain not in el: continue
        # 质量过滤2：排除常见建站/营销服务商域
        if re.search(r"(beamery|300\.cn|hubspot|wix|sentry|example)", el): continue
        result["emails"].append(el)
    result["emails"] = list(dict.fromkeys(result["emails"]))[:5]
    for p in PHONE.findall(blob):
        pp = re.sub(r"[-\s]", "", p)
        # 质量过滤3：座机须是有效格式（021+8位 / 010+8位 / 0755+8位 等）且出现在联系上下文
        if not re.match(r"^(021|010|02\d|0[3-9]\d{2})\d{7,8}$", pp): continue
        ctx = blob[max(0, blob.find(p) - 60): blob.find(p) + 20]
        if not re.search(r"(电|tel|Tel|☎|联系|consult)", ctx): continue
        if pp.startswith("1") and len(pp) == 11:
            result["phones"].append(p.strip() + "(手机号·仅供人工参考,批量触达禁用)")  # 按用户2026-11-08决策：入库备查
        else:
            result["phones"].append(p.strip())
    result["phones"] = list(dict.fromkeys(result["phones"]))[:3]
    m = re.search(r"(?:地址|Address)[:：\s]*([^\s<:]{10,40})", blob)
    if m and re.search(r"(省|市|区|县|路|街|镇|道|大厦|产业园|工业园)", m.group(1)):
        result["address"] = m.group(1).strip()
    result["raw"] = " ".join(texts)[:500]
    if not result["emails"]:
        from app.services.email_finder import search_fallback
        r2 = search_fallback(company)
        cand = r2.get("email", "")
        src_has_company = any(company[:6] in (t + s) for t, u, s in hits)
        if cand and (web_domain and web_domain in cand or (not web_domain and src_has_company)):
            result["emails"].append(cand)
    result["msg"] = f"搜索 {len(hits)} 条 | 官网: {own_site or '未识别'} | 邮箱 {len(result['emails'])} 个"
    return result

PROVIDERS = {
    "deepseek": {"key_field": "DEEPSEEK_API_KEY", "model": "deepseek-chat",
                 "url": "https://api.deepseek.com/chat/completions", "style": "openai"},
    "glm": {"key_field": "GLM_API_KEY", "model": "glm-4-flash",
            "url": "https://open.bigmodel.cn/api/paas/v4/chat/completions", "style": "openai"},
    "doubao": {"key_field": "ARK_API_KEY", "model": "doubao-pro-32k",
               "url": "https://ark.cn-beijing.volces.com/api/v3/chat/completions", "style": "openai"},
    "openai": {"key_field": "OPENAI_API_KEY", "model": "gpt-4o-mini",
               "url": "https://api.openai.com/v1/chat/completions", "style": "openai"},
    "claude": {"key_field": "ANTHROPIC_API_KEY", "model": "claude-sonnet-4-20250514",
               "url": "https://api.anthropic.com/v1/messages", "style": "anthropic"},
    "gemini": {"key_field": "GEMINI_API_KEY", "model": "gemini-2.0-flash",
               "url": "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent", "style": "gemini"},
}

def _load_cfg():
    import json as _j, os as _o
    p = _o.path.join(_o.path.dirname(__file__), "..", "..", "config", ".env.json")
    return (_j.load(open(p)) if _o.path.exists(p) else {}), p

def _call_llm(provider, key, model, system, user, json_mode=True):
    import requests as _rq
    pdef = PROVIDERS[provider]
    if pdef["style"] == "openai":
        extra = {"response_format": {"type": "json_object"}} if (json_mode and provider in ("deepseek", "openai")) else {}
        r = _rq.post(pdef["url"], headers={"Authorization": f"Bearer {key}"},
                     json={"model": model, "messages": [
                         {"role": "system", "content": system or "你是企业信息核查助手，只输出JSON。"},
                         {"role": "user", "content": user}],
                         "temperature": 0.1, "max_tokens": 600, **extra}, timeout=60)
        txt = r.json()["choices"][0]["message"]["content"]
    elif pdef["style"] == "anthropic":
        r = _rq.post(pdef["url"], headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
                     json={"model": model, "max_tokens": 600, "system": system or "你是企业信息核查助手，只输出JSON。",
                           "messages": [{"role": "user", "content": user}]}, timeout=60)
        txt = r.json()["content"][0]["text"]
    else:  # gemini
        r = _rq.post(f"{pdef['url']}?key={key}",
                     json={"contents": [{"parts": [{"text": (system or "") + "\n\n" + user}]}],
                           "generationConfig": {"temperature": 0.1, "maxOutputTokens": 600}}, timeout=60)
        txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    return txt

def _llm_json(prompt, system=""):
    """多厂商 LLM 调用（glm/deepseek/doubao/openai/claude/gemini），返回解析后的 dict"""
    import json as _j, re as _re
    cfg, _ = _load_cfg()
    provider = cfg.get("LLM_PROVIDER", "")
    if not provider or provider not in PROVIDERS:
        import builtins
        if not getattr(builtins, "_llm_warned", False):
            print("⚠️ [enrich] 未配置 LLM Provider（API配置页可选择 glm/deepseek/doubao/openai/claude/gemini）")
            builtins._llm_warned = True
        return None
    key = cfg.get(PROVIDERS[provider]["key_field"])
    if not key: return None
    model = cfg.get("LLM_MODEL") or PROVIDERS[provider]["model"]
    try:
        txt = _call_llm(provider, key, model, system, prompt)
        m2 = _re.search(r"\{[\s\S]*\}", txt)
        return _j.loads(m2.group(0) if m2 else txt)
    except Exception:
        return None

def enrich_v2(company):
    """LLM 主导版：搜索+网页正文全部交给模型判断，类豆包效果"""
    hits = _search(company) + _search(company, "官网 联系方式 email")
    if not hits:
        return {"company": company, "msg": "搜索无结果"}
    seen, candidates = set(), []
    for t, u, s in hits:
        d = re.match(r"https?://([^/]+)", u)
        if d and d.group(1) not in seen and not re.search(r"(baike|baidu|zhihu|douyin|weixin|bilibili)", u, re.I):
            seen.add(d.group(1)); candidates.append({"domain": d.group(1), "title": t[:80], "snippet": s[:150]})
    # 抓取前4个候选页面正文
    pages = []
    for c in candidates[:4]:
        try:
            r = requests.get(f"https://{c['domain']}", timeout=8, headers=UA, verify=False)
            if r.status_code == 200:
                body = re.sub(r"<[^>]+>", " ", r.text)
                pages.append({"domain": c["domain"], "content": body[:3000]})
        except Exception:
            pass
    prompt = f"""目标公司：{company}

以下是搜索引擎结果和网页正文。请综合判断并抽取该公司的真实信息。
【搜索结果】{json.dumps(candidates[:8], ensure_ascii=False)}
【网页正文】{json.dumps(pages, ensure_ascii=False)}

规则：
1. official_website：判断哪个域名是该公司官网（警惕：招聘网站、B2B平台、新闻站、同行业其他公司都不是）
2. emails：只收录确实属于该公司的企业邮箱（官网正文里出现的优先），没有就空数组
3. phones：座机/400电话；个人手机号单独放 mobiles
4. 不确定的字段填 null 或空，宁缺毋滥
输出JSON：{{"official_website":"","emails":[],"phones":[],"mobiles":[],"address":"","confidence":"high/medium/low","reason":"简述判断依据"}}"""
    r = _llm_json(prompt)
    if not r:
        return {"company": company, "msg": "LLM 调用失败，请检查 API 配置"}
    return {"company": company, "website": r.get("official_website") or "", "emails": r.get("emails") or [],
            "phones": r.get("phones") or [], "mobiles": r.get("mobiles") or [], "address": r.get("address") or "",
            "confidence": r.get("confidence"), "reason": r.get("reason", ""), "candidates_checked": len(candidates),
            "msg": f"LLM 判断（置信度 {r.get('confidence')}）：{r.get('reason', '')[:60]}"}

def enrich_agent(company):
    """任务型 Agent：LLM 多轮决策（搜→读→追查contact页→抽取→核验），类豆包效果
    证据链：email_sources 记录每个邮箱的来源页面与原文片段（Jev 式「邮箱有来源」）"""
    trace = []
    email_src = {}   # 邮箱 → {"url": 来源页面, "snippet": 原文片段}
    # ── 轮1：找官网 ──
    hits = _search(company, "官网") + _search(company)
    cands, seen = [], set()
    for t, u, s in hits:
        d = re.match(r"https?://([^/]+)", u)
        if d and d.group(1) not in seen and not re.search(r"(baike|baidu|zhihu|douyin|weixin|bilibili|amap|17track|steam|tl-c|10times|expo|fair)", u, re.I):
            seen.add(d.group(1)); cands.append({"domain": d.group(1), "title": t[:70], "snippet": s[:120]})
    r1 = _llm_json(f"目标公司:{company}\n搜索候选:{json.dumps(cands[:8], ensure_ascii=False)}\n判断哪个域名是该公司官网。输出{{\"domain\":\"\",\"confidence\":\"high/medium/low\"}}；没有可信官网则domain填空字符串")
    site = (r1 or {}).get("domain", "").strip()
    conf = (r1 or {}).get("confidence", "low")
    trace.append(f"轮1 找官网: {site or '未找到'} (置信度 {conf})，候选 {len(cands)} 个")
    result = {"company": company, "website": site, "emails": [], "phones": [], "mobiles": [], "address": "",
              "trace": trace, "confidence": conf, "source_urls": [u for _, u, _ in hits[:8]], "email_sources": email_src}
    if not site:
        result["msg"] = "LLM 判定无可信官网（宁缺毋滥）"; return result
    # ── 轮1.5：官网核验（抓首页标题反向确认，防止LLM错配） ──
    if site:
        home_title, home_ok = "", False
        try:
            r = requests.get(f"https://{site}", timeout=8, headers=UA, verify=False)
            home_title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))[:600]
            home_ok = r.status_code == 200
        except Exception:
            try:
                r = requests.get(f"http://{site}", timeout=8, headers=UA)
                home_title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))[:600]
                home_ok = r.status_code == 200
            except Exception: pass
        rv = _llm_json(f"公司:{company}\n候选官网首页内容:{home_title}\n这个网站确实是该公司的官网吗？输出{{\"belong\":true/false,\"reason\":\"一句话\"}}") or {}
        if not rv.get("belong"):
            trace.append(f"轮1.5 核验: {site} 不属于该公司（{rv.get('reason','')}）→ 弃用")
            site = ""
        else:
            trace.append(f"轮1.5 核验通过: {site}（{rv.get('reason','')[:40]}）")
    result["msg"] = f"官网 {site}（置信度 {conf}）" if site else "LLM 判定无可信官网（宁缺毋滥）"
    if not site:
        result["website"] = ""
        result["fail_reason"] = "搜索引擎结果里找不到可信的独立官网（可能只有B2B平台页，或公司规模太小无站）"
        return result

    # ── 轮2：抓首页，提取页面内链接让 LLM 选"哪个可能是联系页" ──
    pages, links = {}, []
    def _get(u):
        """同时试 https/http，返回含更多信息量的那个（国内小站证书常有问题，https可能返回错误页）"""
        best = ""
        for proto in ("https", "http"):
            try:
                r = requests.get(f"{proto}://{u}", timeout=8, headers=UA, verify=False)
                if r.status_code == 200 and len(r.text) > 500:
                    # 错误页/跳转页特征少正文；取文本密度更高的
                    import html as _h
                    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))
                    if len(txt) > len(best) and ("公司" in txt or "@" in txt or "电话" in txt):
                        best = r.text
            except Exception: continue
        return best
    html = _get(site)
    if html:
        for href, txt in re.findall(r'<a[^>]+href="([^"#]+)"[^>]*>([^<]{2,20})</a>', html):
            if re.search(r"(联系|contact|about|关于|lianxi|触|咨询)", txt + href, re.I):
                links.append({"url": href[:120], "text": txt.strip()[:20]})
        links = list({l["url"]: l for l in links}.values())[:15]
        body = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>|<[^>]+>", " ", html)
        pages["/"] = body[:1500]
    picks = _llm_json(f"官网:{site}\n页面链接:{json.dumps(links, ensure_ascii=False)}\n哪些链接最可能包含联系方式页（地址/邮箱/电话）？最多选2个。输出{{\"urls\":[\"绝对或相对路径\"]}}") or {}
    trace.append(f"轮2 首页已抓，提取链接{len(links)}个，LLM选中: {picks.get('urls', [])}")
    for u in (picks.get("urls") or [])[:2]:
        if not isinstance(u, str): continue
        full = u if u.startswith("http") else f"https://{site}{u if u.startswith('/') else '/' + u}"
        h2 = _get(full.replace("https://", "").replace("http://", ""))
        if h2:
            body = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>|<[^>]+>", " ", h2)
            pages[u[:40]] = body[:6000]
            # 全文确定性抽取（不截断），邮箱/座机先收下；同时记录证据链（来源页+原文片段）
            site_dom = site.replace("www.", "")
            for em in EMAIL.finditer(body):
                el = em.group(0).lower()
                if not FREE.search(el) and site_dom in el and el not in result["emails"]:
                    result["emails"].append(el)
                    email_src[el] = {"url": full[:200],
                                     "snippet": re.sub(r"\s+", " ", body[max(0, em.start() - 60): em.start() + 80])[:200]}
            for ph in re.findall(r"0\d{2,3}-\d{7,8}|400-?\d{3}-?\d{4}", body):
                if ph.strip() not in result["phones"] and len(result["phones"]) < 3:
                    result["phones"].append(ph.strip())
    trace.append(f"轮2.5 抓取联系页: {list(pages.keys())}，全文正则已抽取: 邮箱{len(result['emails'])}")

    # ── 轮3：LLM 从页面正文抽取联系方式 ──
    if pages:
        r3 = _llm_json(f"目标公司:{company} 官网:{site}\n页面正文:{json.dumps(pages, ensure_ascii=False)}\n抽取该公司的联系信息。规则:邮箱必须是以该官网域名为后缀的企业邮箱或页面上明确属于该公司的邮箱;座机/400放phones;个人手机号放mobiles;不确定不填。\n输出{{\"emails\":[],\"phones\":[],\"mobiles\":[],\"address\":\"\"}}")
        r3 = r3 or {}
        # 合并而非覆盖：LLM结果 ∪ 全文正则结果
        for em in (r3.get("emails") or []):
            em = str(em).lower()
            if em not in result["emails"] and len(result["emails"]) < 5:
                result["emails"].append(em)
                # LLM 抽的邮箱反查它出现在哪个页面，补齐证据链
                page_hit = next((f"https://{site}{k}" for k, b2 in pages.items() if em in b2), f"https://{site}")
                email_src[em] = {"url": page_hit[:200], "snippet": ""}
        for ph in (r3.get("phones") or []):
            if ph not in result["phones"] and len(result["phones"]) < 3: result["phones"].append(ph)
        result["mobiles"] = (r3.get("mobiles") or [])[:3]
        result["address"] = ((r3.get("address") or "") or result.get("address", ""))[:80]
        # 双保险：正则直接扫页面，与LLM结果合并（LLM漏抽时兜底）
        site_dom = site.replace("www.", "")
        for pk, body in pages.items():
            for em in EMAIL.finditer(body):
                el = em.group(0).lower()
                if not FREE.search(el) and site_dom in el and el not in result["emails"]:
                    result["emails"].append(el)
                    email_src[el] = {"url": f"https://{site}{pk if pk.startswith('/') else ''}"[:200],
                                     "snippet": re.sub(r"\s+", " ", body[max(0, em.start() - 60): em.start() + 80])[:200]}
            for ph in re.findall(r"0\d{2,3}-\d{7,8}|400-?\d{3}-?\d{4}", body):
                ph2 = ph.strip()
                if ph2 not in result["phones"] and len(result["phones"]) < 3:
                    result["phones"].append(ph2)
        result["emails"] = result["emails"][:5]
        if not result["emails"]:
            try:
                import dns.resolver as _dr2
                _dr2.resolve(site_dom, "MX")
                result["fail_reason"] = f"官网 {site} 存在但页面未公开邮箱；域名有MX但无法确定前缀，可人工访问官网联系页"
            except Exception:
                result["fail_reason"] = f"官网 {site} 无公开邮箱，且域名无企业邮箱MX（该公司大概率用QQ/163等免费邮箱收信，按合规规则放弃）"
        else:
            result["fail_reason"] = ""
        trace.append(f"轮3 LLM抽取+正则兜底: 邮箱{len(result['emails'])} 座机{len(result['phones'])} 手机{len(result['mobiles'])}")
    # 兜底：官网域名推导 info@域名，MX 通过则标记 catchall（可尝试触达）
    site_dom0 = (result.get("website") or "").replace("www.", "")
    if not result["emails"] and site_dom0:
        try:
            import dns.resolver as _dr
            mx = _dr.resolve(site_dom0, "MX")
            result["emails"] = [f"info@{site_dom0}"]
            result["confidence"] = "low"
            email_src[f"info@{site_dom0}"] = {"url": f"https://{site_dom0}", "snippet": "官网未公开邮箱，域名 MX 校验通过后推导（发送前建议人工确认）"}
            trace.append(f"官网无公开邮箱 → 推导 info@{site_dom0}（MX校验通过，标记待验证）")
        except Exception:
            pass
    # 最终一致性守卫：邮箱必须与官网同域；无官网一律不收邮箱（宁缺毋滥）
    site_dom = (result.get("website") or "").replace("www.", "")
    if site_dom:
        result["emails"] = [x for x in result["emails"] if site_dom in x]
    else:
        result["emails"] = []
        result["phones"] = []
        result["address"] = ""
    result["email_sources"] = {k: v for k, v in email_src.items() if k in result["emails"]}
    return result
