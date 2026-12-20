/** 客户线索池：筛选/标签页/表格/批量操作/详情抽屉/新增/导入 */
import { get, post, upload, download } from '../api'
import { esc, toast, confirmBox, openDrawer, openDlg, stars, fmtDT, fmtDate } from '../ui'
import type { Lead, BatchStatus, CleanupStatus, ImportResult, StatsResp, ListResp, FollowUp } from '../types'

const INDUSTRIES = ['机械设备','纺织服装','电子元器件','五金工具','汽配','家居用品','LED照明','包装材料']
const PROVINCES = ['江苏','浙江','广东','山东','上海','安徽','福建','河北']
const SOURCES = ['探迹', '政采网', '跨境魔方', '企业名录', '招投标', '搜索发现', '货运展会', '货运全球网', '提单数据', '手动导入']
const ST: Record<string, string> = { new: '新线索', copying: '文案中', ready: '可发信', blacklist: '黑名单' }
const ST_TAG: Record<string, string> = { new: 'dark', copying: 'dark-orange', ready: 'dark-green', blacklist: 'gray' }
const ST_DOT: Record<string, string> = { new: 'dark', copying: 'dark-orange', ready: 'dark-green' }
const VTIP: Record<string, string> = {
  valid: '✅ 有效可触达：已确认此邮箱真实存在，可直接开发',
  catchall: '🟡 可尝试触达：对方服务器未拒绝，建议正常开发',
  invalid: '❌ 无效地址：已确认不存在，请勿使用',
  free: '免费个人邮箱：公司合规规则禁用',
  greylist: '⏳ 暂时无法确认，稍后重新校验',
  unknown: '❓ 对方不允许检测，可按正常流程尝试',
}
const TABS = [
  ['', '全部'], ['new', '新线索'], ['HAS_EMAIL', '有邮箱'], ['PARTNER', '🤝 已合作'],
  ['REPLIED', '💬 已回复'], ['copying', '文案生成中'], ['ready', '可发信'], ['blacklist', '黑名单'],
]

const f = { q: '', industry: '', province: '', source: '', status: '', lane_q: '', pod: '', commodity: '', page: 1, size: 10 }
let rows: Lead[] = []
let total = 0
let counts: Record<string, number> = {}
const sel = new Set<number>()
let drawerId: number | null = null
let digTimer: ReturnType<typeof setInterval> | null = null
let cleanupTimer: ReturnType<typeof setInterval> | null = null
let cleanCount = 0
let digRunning = false

export default {
  title: '客户线索池',
  async render(root: HTMLElement) {
    root.innerHTML = `
    <div class="card">
      <div class="row" style="margin-bottom:12px">
        <input class="input" id="f-q" placeholder="🔍 搜索 公司名 / 联系人" style="flex:2;min-width:180px">
        <input class="input" id="f-lane" placeholder="🚢 航线/港口/商品 狙击" style="flex:1;min-width:150px">
        <select class="input" id="f-ind" style="flex:1;min-width:110px"><option value="">行业</option>${INDUSTRIES.map(i => `<option>${esc(i)}</option>`).join('')}</select>
        <select class="input" id="f-prov" style="flex:1;min-width:110px"><option value="">省份</option>${PROVINCES.map(p => `<option>${esc(p)}</option>`).join('')}</select>
        <select class="input" id="f-src" style="flex:1;min-width:110px"><option value="">来源渠道</option>${SOURCES.map(s => `<option>${esc(s)}</option>`).join('')}</select>
        <button class="btn primary" id="btn-search">查询</button>
        <button class="btn" id="btn-reset">重置</button>
      </div>
      <div class="tabs" id="tabs"></div>
      <div class="tbl-wrap"><table class="tbl" id="tbl">
        <thead><tr><th style="width:40px"><input type="checkbox" class="checkbox" id="sel-all"></th>
          <th style="min-width:220px">公司</th><th style="width:120px">决策人</th><th style="min-width:180px">企业邮箱</th>
          <th style="width:90px">来源</th><th style="width:100px">采集时间</th><th style="width:120px">评分</th>
          <th style="width:90px">状态</th><th style="width:190px">操作</th></tr></thead>
        <tbody></tbody>
      </table></div>
      <div class="row" style="justify-content:space-between;margin-top:14px">
        <div class="row" style="gap:8px">
          <button class="btn success" id="btn-gen-sel" disabled>批量生成文案 (0)</button>
          <button class="btn primary" id="btn-add">＋ 新增客户</button>
          <button class="btn" id="btn-import">📥 导入CSV</button>
          <button class="btn warning" id="btn-dig" style="background:#fff7e6;border-color:#ffd591;color:#d48806">🤖 Agent批量深挖</button>
          <button class="btn" id="btn-verify">✅ 批量校验邮箱</button>
          <button class="btn plain-danger" id="btn-clean">🧹 清理无邮箱(…)</button>
          <span class="dim" id="dig-st"></span>
        </div>
        <div class="pager" id="pager" style="margin:0"></div>
      </div>
    </div>`

    const rootq = <T extends HTMLElement = HTMLElement>(s: string) => root.querySelector(s) as T

    // URL 预设（航线狙击页「🎯 狙击此航线」跳转带 lane_q）
    try {
      const usp = new URLSearchParams(location.search)
      const lq = usp.get('lane_q') || ''
      if (lq) { f.lane_q = lq; f.status = '' }
    } catch {}
    if (f.lane_q) rootq<HTMLInputElement>('#f-lane').value = f.lane_q

    // ---------- 数据 ----------
    async function load() {
      const params: Record<string, any> = { ...f, partner: -1, replied: -1, hide_invalid: 1 }
      if (f.status === 'HAS_EMAIL') { params.status = ''; params.has_email = 1 }
      if (f.status === 'PARTNER') { params.status = ''; params.partner = 1 }
      if (f.status === 'REPLIED') { params.status = ''; params.partner = -1; params.replied = 1 }
      const d = await get<ListResp<Lead>>('/leads', params)
      rows = d.items; total = d.total
      const dash = await get<StatsResp>('/stats')
      counts = { all: d.total, ...(dash.by_status || {}) }
      try { cleanCount = (await get<CleanupStatus>('/cleanup/status')).no_email } catch {}
      renderTabs(); renderTable(); renderPager(); renderButtons()
    }

    function renderTabs() {
      const cnt = (v: string) => v === '' ? counts.all || 0 : v === 'HAS_EMAIL' ? counts.has_email || 0 : counts[v] || 0
      rootq('#tabs').innerHTML = TABS.map(([v, l]) =>
        `<a data-v="${v}" class="${f.status === v ? 'active' : ''}">${l}${cnt(v) ? `<span class="cnt">${cnt(v)}</span>` : ''}</a>`).join('')
      rootq('#tabs').querySelectorAll('a').forEach(a => {
        a.addEventListener('click', () => { f.status = (a as HTMLElement).dataset.v!; f.page = 1; load() })
      })
    }

    function renderTable() {
      const tbody = rootq('#tbl tbody')
      tbody.innerHTML = rows.map(r => `<tr class="clickable" data-id="${r.id}">
        <td><input type="checkbox" class="checkbox" data-sel="${r.id}" ${sel.has(r.id) ? 'checked' : ''}></td>
        <td><div class="co"><div class="co-logo">${esc(r.company[0] || '?')}</div>
          <div><div style="font-weight:600">${esc(r.company)}
            ${r.is_partner ? '<span class="tag dark-green">🤝 已合作</span>' : ''}
            ${r.replied ? '<span class="tag orange">已回复</span>' : ''}</div>
            <div class="dim">${esc(r.industry)} · ${esc(r.province)}</div>
            ${r.lane ? `<div style="margin-top:2px"><span class="tag blue" style="font-size:11px">🚢 ${esc(r.lane)}</span>${r.commodity ? `<span class="dim" style="font-size:11px;margin-left:4px">${esc(r.commodity)}</span>` : ''}${r.volume ? `<span class="dim" style="font-size:11px;margin-left:4px">${esc(r.volume)}</span>` : ''}</div>` : ''}</div></div></td>
        <td>${esc(r.contact)}<div class="dim">${esc(r.title || '')}</div></td>
        <td><div class="row" style="gap:6px;flex-wrap:nowrap">${r.email
          ? `<span style="font-size:13px">${esc(r.email)}</span>
             <span class="dot v-${r.email_valid || 'none'}" title="${esc(VTIP[r.email_valid] || '未校验')}"></span>
             ${r.email_source_url ? `<span class="ev-badge" data-ev="${r.id}" title="📎 来源页面：${esc(r.email_source_url)}${r.email_evidence ? '\n原文：' + esc(r.email_evidence) : ''}">📎 有来源</span>` : ''}`
          : '<span class="tag red">缺邮箱</span>'}</div></td>
        <td><span class="tag gray">${esc(r.source)}</span></td>
        <td class="dim">${fmtDT(r.created_at)}</td>
        <td>${stars(r.score)}</td>
        <td><span class="tag ${ST_DOT[r.status] || ST_TAG[r.status]}">${ST[r.status] || esc(r.status)}</span></td>
        <td style="white-space:nowrap">
          ${!r.email ? `<button class="btn link warning" data-find="${r.id}">找邮箱</button>` : ''}
          <button class="btn link" data-gen="${r.id}" ${r.status === 'blacklist' || !r.email ? 'disabled' : ''}>生成文案</button>
          <button class="btn link" data-detail="${r.id}">详情</button>
          <button class="btn link ${r.is_partner ? 'success' : ''}" data-partner="${r.id}">${r.is_partner ? '合作中' : '标合作'}</button>
          <button class="btn link danger" data-black="${r.id}">拉黑</button>
        </td>
      </tr>`).join('')
      if (!rows.length) tbody.innerHTML = '<tr><td colspan="9"><div class="empty">没有符合条件的线索</div></td></tr>'
      bindTable()
    }

    function renderPager() {
      const pages = Math.max(1, Math.ceil(total / f.size))
      rootq('#pager').innerHTML = `<span>共 ${total} 条</span>` +
        (pages > 1 ? Array.from({ length: pages }, (_, i) => `<button class="${f.page === i + 1 ? 'cur' : ''}" data-p="${i + 1}">${i + 1}</button>`).join('') : '')
      rootq('#pager').querySelectorAll('button[data-p]').forEach(b => {
        b.addEventListener('click', () => { f.page = Number((b as HTMLElement).dataset.p); load() })
      })
    }

    function renderButtons() {
      const selLeads = rows.filter(r => sel.has(r.id) && r.email)
      const genBtn = rootq('#btn-gen-sel') as HTMLButtonElement
      genBtn.textContent = `批量生成文案 (${selLeads.length})`
      genBtn.disabled = selLeads.length === 0
      ;(rootq('#btn-clean') as HTMLElement).textContent = `🧹 清理无邮箱(${cleanCount})`
      ;(rootq('#btn-clean') as HTMLButtonElement).disabled = cleanCount === 0
    }

    // ---------- 表格交互 ----------
    function bindTable() {
      rootq('#sel-all').addEventListener('change', e => {
        const on = (e.target as HTMLInputElement).checked
        sel.clear()
        rows.forEach(r => sel.add(r.id))
        rootq('#tbl').querySelectorAll('[data-sel]').forEach(c => ((c as HTMLInputElement).checked = on))
        renderButtons()
      })
      rootq('#tbl').querySelectorAll('[data-sel]').forEach(c => {
        c.addEventListener('change', e => {
          e.stopPropagation()
          const id = Number((e.target as HTMLElement).dataset.sel)
          ;(e.target as HTMLInputElement).checked ? sel.add(id) : sel.delete(id)
          renderButtons()
        })
      })
      rootq('#tbl').querySelectorAll('tr.clickable').forEach(tr => {
        tr.addEventListener('click', e => {
          if ((e.target as HTMLElement).closest('button,input,.ev-badge')) return
          openDetail(Number((tr as HTMLElement).dataset.id))
        })
      })
      rootq('#tbl').querySelectorAll('.ev-badge').forEach(b => {
        b.addEventListener('click', e => {
          e.stopPropagation()
          const r = rows.find(x => x.id === Number((e.target as HTMLElement).dataset.ev))
          if (r) openDetail(r.id)
        })
      })
      rootq('#tbl').querySelectorAll('[data-find]').forEach(b => {
        b.addEventListener('click', async e => {
          e.stopPropagation()
          const id = Number((e.target as HTMLElement).dataset.find)
          toast('正在从官网/搜索引擎挖掘邮箱…', 'info')
          const r = await post<{ ok: boolean; msg: string; via?: string }>(`/leads/${id}/find-email`)
          r.ok ? toast(`${r.msg}（来源：${r.via}）`) : toast(r.msg, 'warning')
          load()
        })
      })
      rootq('#tbl').querySelectorAll('[data-gen]').forEach(b => {
        b.addEventListener('click', async e => {
          e.stopPropagation()
          await genCopy([Number((e.target as HTMLElement).dataset.gen)])
        })
      })
      rootq('#tbl').querySelectorAll('[data-partner]').forEach(b => {
        b.addEventListener('click', async e => {
          e.stopPropagation()
          const id = Number((e.target as HTMLElement).dataset.partner)
          const r = rows.find(x => x.id === id)!
          if (!(await confirmBox(r.is_partner ? '取消合作标记？' : '标记为已合作客户？（将不再发送开发信）'))) return
          await post(`/leads/${id}/partner?val=${r.is_partner ? 0 : 1}`)
          toast(r.is_partner ? '已取消合作标记' : '已标记为合作客户，批量发送将自动排除')
          load()
        })
      })
      rootq('#tbl').querySelectorAll('[data-black]').forEach(b => {
        b.addEventListener('click', async e => {
          e.stopPropagation()
          const id = Number((e.target as HTMLElement).dataset.black)
          if (!(await confirmBox('加入黑名单后永不触达？'))) return
          await post(`/leads/${id}/blacklist`)
          toast('已加入黑名单')
          load()
        })
      })
      rootq('#tbl').querySelectorAll('[data-detail]').forEach(b => {
        b.addEventListener('click', e => {
          e.stopPropagation()
          openDetail(Number((e.target as HTMLElement).dataset.detail))
        })
      })
    }

    async function genCopy(ids: number[]) {
      const d = await post<{ generated: number; mode: string }>('/copies/generate-v2', { lead_ids: ids })
      toast(`已按提示词模板生成 ${d.generated} 条（${d.mode}）`)
      load()
    }

    // ---------- 详情抽屉 ----------
    async function openDetail(id: number) {
      drawerId = id
      const { body, close } = openDrawer(esc(rows.find(r => r.id === id)?.company || '线索详情'))
      const render = async () => {
        const r = rows.find(x => x.id === id)
        if (!r) { close(); return }
        let trace: string[] = []
        try { const arr = JSON.parse(r.enrich_trace || '[]'); if (Array.isArray(arr)) trace = arr.map(String) } catch {}
        const fus = (await get<{ items: FollowUp[] }>(`/followups/${id}`)).items
        body.innerHTML = `
          <div class="co"><div class="co-logo big">${esc(r.company[0] || '?')}</div>
            <div><div style="font-weight:700">${esc(r.company)}</div><div class="dim">${esc(r.industry)} · ${esc(r.province)}</div></div></div>
          <table class="desc">
            <tr><td>联系人</td><td>${esc(r.contact)}（${esc(r.title || '')}）</td></tr>
            <tr><td>企业邮箱</td><td>${esc(r.email || '待挖掘')}</td></tr>
            ${r.email ? `<tr><td>邮箱来源</td><td>${r.email_source_url ? `<a href="${esc(r.email_source_url)}" target="_blank" style="font-size:12px">${esc(r.email_source_url.slice(0, 42))}</a>` : '<span class="dim">—（历史线索，暂无来源记录）</span>'}${r.email_evidence ? `<div class="dim" style="margin-top:4px">📄 「${esc(r.email_evidence)}」</div>` : ''}</td></tr>` : ''}
            <tr><td>电话</td><td>${esc(r.phone || '—')}</td></tr>
            ${r.lane || r.commodity ? `<tr><td>航线画像</td><td>${r.lane ? `<span class="tag blue">🚢 ${esc(r.lane)}</span> ` : ''}${r.commodity ? `<span class="tag gray">${esc(r.commodity)}</span> ` : ''}${r.volume ? `<span class="dim">📦 ${esc(r.volume)}</span>` : ''}${r.last_ship_at ? `<span class="dim" style="margin-left:6px">最近出运 ${esc(r.last_ship_at)}</span>` : ''}</td></tr>` : ''}
            <tr><td>来源渠道</td><td>${esc(r.source)}</td></tr>
            <tr><td>评分</td><td>${stars(r.score)}</td></tr>
            <tr><td>历史发送</td><td>${r.send_count || 0} 次</td></tr>
            <tr><td>入库时间</td><td>${fmtDate(r.created_at)}</td></tr>
          </table>
          ${trace.length ? `<div style="font-weight:600;margin:16px 0 8px">🤖 Agent 深挖轨迹（每一步都有据可查）</div>
            ${trace.map(t => `<div class="trace-line">▸ ${esc(t)}</div>`).join('')}` : ''}
          <button class="btn primary" id="d-gen" style="width:100%;margin:16px 0" ${r.status === 'blacklist' || !r.email ? 'disabled' : ''}>为该客户生成文案</button>
          <div style="font-weight:600;margin:14px 0 8px">跟进记录 <button class="btn link sm" id="d-refresh">刷新</button></div>
          <div class="row" style="margin-bottom:8px">
            <select class="input" id="fu-type" style="width:90px;flex:none">${['回复','电话','微信','拜访','邮件','备注'].map(t => `<option>${t}</option>`).join('')}</select>
            <input class="input" id="fu-next" placeholder="下一步动作(选填)" style="flex:1">
          </div>
          <textarea class="input" id="fu-content" rows="2" placeholder="跟进内容：如客户回复有意向，询问了中东航线价格…"></textarea>
          <button class="btn primary sm" id="fu-add" style="margin-top:8px">＋ 添加跟进</button>
          <div class="tline" style="margin-top:14px">
            ${fus.map(fu => `<div class="tline-item ${fu.type === '回复' ? 'success' : fu.type === '电话' ? 'primary' : ''}">
              <div class="dim">${fmtDT(fu.created_at)} · ${esc(fu.type)}</div>
              ${esc(fu.content)}
              ${fu.next_action ? `<div style="color:#fa8c16;font-size:12px">⏭ 下一步：${esc(fu.next_action)} ${esc(fu.next_at || '')}</div>` : ''}
            </div>`).join('') || '<div class="dim">暂无跟进记录</div>'}
          </div>`
        body.querySelector('#d-gen')!.addEventListener('click', () => genCopy([id]))
        body.querySelector('#d-refresh')!.addEventListener('click', render)
        body.querySelector('#fu-add')!.addEventListener('click', async () => {
          const content = (body.querySelector('#fu-content') as HTMLTextAreaElement).value.trim()
          if (!content) return toast('请填写跟进内容', 'warning')
          await post('/followups', {
            lead_id: id,
            type: (body.querySelector('#fu-type') as HTMLSelectElement).value,
            content,
            next_action: (body.querySelector('#fu-next') as HTMLInputElement).value,
          })
          toast('已记录跟进')
          render()
        })
      }
      void close
      await render()
    }

    // ---------- 批量操作 ----------
    rootq('#btn-search').addEventListener('click', () => {
      f.q = rootq<HTMLInputElement>('#f-q').value.trim()
      f.lane_q = rootq<HTMLInputElement>('#f-lane').value.trim()
      f.industry = rootq<HTMLSelectElement>('#f-ind').value
      f.province = rootq<HTMLSelectElement>('#f-prov').value
      f.source = rootq<HTMLSelectElement>('#f-src').value
      f.page = 1
      load()
    })
    rootq('#f-q').addEventListener('keyup', e => { if (e.key === 'Enter') rootq('#btn-search').click() })
    rootq('#f-lane').addEventListener('keyup', e => { if (e.key === 'Enter') rootq('#btn-search').click() })
    ;['#f-ind', '#f-prov', '#f-src'].forEach(s => rootq(s).addEventListener('change', () => rootq('#btn-search').click()))
    rootq('#btn-reset').addEventListener('click', () => {
      Object.assign(f, { q: '', lane_q: '', industry: '', province: '', source: '', page: 1 })
      rootq<HTMLInputElement>('#f-q').value = ''
      rootq<HTMLInputElement>('#f-lane').value = ''
      ;['#f-ind', '#f-prov', '#f-src'].forEach(s => (rootq<HTMLSelectElement>(s).value = ''))
      load()
    })
    rootq('#btn-gen-sel').addEventListener('click', () => genCopy(rows.filter(r => sel.has(r.id) && r.email).map(r => r.id)))

    rootq('#btn-dig').addEventListener('click', async () => {
      const d = await post<{ ok: boolean; msg: string }>('/enrich-batch', undefined, { limit: 10 })
      if (!d.ok) return toast(d.msg, 'warning')
      toast('批量深挖已启动：高评分缺邮箱线索优先，每条间隔≥15s')
      digRunning = true
      if (digTimer) clearInterval(digTimer)
      digTimer = setInterval(async () => {
        const s = await get<BatchStatus>('/enrich-batch/status')
        ;(rootq('#dig-st') as HTMLElement).innerHTML = s.running
          ? `<span style="color:#d48806">${esc(s.current)} (${s.done}/${s.total})</span>` : ''
        if (!s.running) {
          if (digTimer) clearInterval(digTimer)
          digRunning = false
          load()
          toast('深挖完成，线索已补全')
        }
      }, 5000)
    })

    rootq('#btn-verify').addEventListener('click', async () => {
      const d = await post<{ ok: boolean; msg: string }>('/verify-batch', undefined, { limit: 20 })
      d.ok ? toast(d.msg) : toast(d.msg, 'warning')
      setTimeout(load, 15000); setTimeout(load, 60000)
    })

    rootq('#btn-clean').addEventListener('click', async () => {
      if (!(await confirmBox('清理无邮箱线索', '缺邮箱线索先补挖一轮，仍无邮箱将连同文案/跟进记录一并删除（每批最多100条，限速15s/条）'))) return
      const d = await post<{ ok: boolean; msg: string }>('/cleanup-no-email', undefined, { limit: 100 })
      if (!d.ok) return toast(d.msg, 'warning')
      toast('清理已启动：补挖一轮→仍无邮箱删除（后台限频运行）')
      if (cleanupTimer) clearInterval(cleanupTimer)
      cleanupTimer = setInterval(async () => {
        const s = await get<CleanupStatus>('/cleanup/status')
        cleanCount = s.no_email
        renderButtons()
        if (!s.running) { if (cleanupTimer) clearInterval(cleanupTimer); load(); toast('清理完成') }
      }, 30000)
    })

    // ---------- 新增客户 ----------
    rootq('#btn-add').addEventListener('click', () => {
      const { box, close } = openDlg('＋ 手动录入客户', 520)
      const F = (id: string, label: string, span = 1) => `<div class="field" style="flex:${span}"><label>${label}</label><input class="input" id="${id}" /></div>`
      box.insertAdjacentHTML('beforeend', `
        <div class="form-row">${F('a-company', '公司名称 *', 2)}
          <div class="field"><label>合作状态</label><select class="input" id="a-partner"><option value="0">未合作（可触达）</option><option value="1">已合作（不发开发信）</option></select></div></div>
        <div class="form-row">${F('a-contact', '联系人')}${F('a-title', '职位')}</div>
        <div class="form-row">${F('a-email', '企业邮箱')}${F('a-phone', '电话')}</div>
        <div class="form-row">${F('a-website', '官网')}${F('a-industry', '行业')}</div>
        <div class="form-row">${F('a-province', '省份/城市')}${F('a-note', '备注')}</div>
        <div class="alert info">录入后自动同步云端数据库 · 来源标注「手动录入」· 如为已合作客户将自动排除批量发送</div>
        <div class="dlg-foot"><button class="btn" id="a-cancel">取消</button><button class="btn primary" id="a-ok">保存并同步云端</button></div>`)
      box.querySelector('#a-cancel')!.addEventListener('click', close)
      box.querySelector('#a-ok')!.addEventListener('click', async () => {
        const val = (id: string) => (box.querySelector('#' + id) as HTMLInputElement).value.trim()
        if (!val('a-company')) return toast('公司名称必填', 'warning')
        const r = await post<{ ok: boolean; msg: string }>('/leads/manual', {
          company: val('a-company'), contact: val('a-contact'), title: val('a-title'), email: val('a-email'),
          phone: val('a-phone'), website: val('a-website'), industry: val('a-industry'),
          province: val('a-province'), note: val('a-note'), is_partner: Number(val('a-partner')) || 0,
        })
        if (!r.ok) return toast(r.msg, 'warning')
        toast(r.msg)
        close(); load()
      })
    })

    // ---------- 导入 CSV ----------
    rootq('#btn-import').addEventListener('click', () => {
      const { box, close } = openDlg('📥 导入客户线索（CSV）', 560)
      let file: File | null = null
      box.insertAdjacentHTML('beforeend', `
        <div class="alert info">1. 下载模板按格式填写（必须包含「公司名称」列）· 2. 不超过 10MB · 3. 邮箱格式自动校验 · 4. 与现有线索去重 · 5. 来源标注「手动导入」<br>
        🚢 提单数据（国贸通/启航等）导出后，把列名对齐模板新增的「起运港/目的港/商品/箱量/最近出运」即可导入；<b>同公司多票自动合并为航线画像</b>，可在「航线狙击」页按航线筛选</div>
        <button class="btn success plain" id="i-tpl" style="margin-bottom:12px">⬇️ 下载导入模板</button>
        <input type="file" class="input" id="i-file" accept=".csv" />
        <div id="i-result"></div>
        <div class="dlg-foot"><button class="btn" id="i-close">关闭</button><button class="btn primary" id="i-ok">开始导入</button></div>`)
      box.querySelector('#i-tpl')!.addEventListener('click', () => download('/import/template', '线索导入模板.csv'))
      box.querySelector('#i-close')!.addEventListener('click', close)
      box.querySelector('#i-file')!.addEventListener('change', e => {
        file = (e.target as HTMLInputElement).files?.[0] || null
        if (file && file.size > 10 * 1024 * 1024) { toast('文件超过10MB限制', 'error'); close() }
      })
      box.querySelector('#i-ok')!.addEventListener('click', async () => {
        if (!file) return toast('请先选择 CSV 文件', 'warning')
        const btn = box.querySelector('#i-ok') as HTMLButtonElement
        btn.disabled = true
        try {
          const r = await upload<ImportResult>('/import', file)
          const boxR = box.querySelector('#i-result') as HTMLElement
          boxR.innerHTML = `<div class="alert ${r.imported > 0 ? 'success' : 'warning'}" style="margin-top:12px">
            导入完成：成功 <b>${r.imported}</b> 条 · 重复跳过 ${r.dup} 条 · 格式问题 ${r.invalid_count} 条
            ${(r.invalid || []).slice(0, 5).map(iv => `<div class="dim" style="color:#d48806">第 ${iv.line} 行：${esc(iv.reason)}</div>`).join('')}
          </div>`
          toast(`导入完成：新增 ${r.imported} 条，跳过重复 ${r.dup} 条`)
          load()
        } catch (err: any) {
          toast(err.message || '导入失败', 'error')
        } finally { btn.disabled = false }
      })
    })

    await load()
    return () => { if (digTimer) clearInterval(digTimer); if (cleanupTimer) clearInterval(cleanupTimer) }
  },
}
