/** 回信工作台 */
import { get, post } from '../api'
import { esc, toast, fmtDT } from '../ui'
import type { InboundMail, InboxScanStatus, ListResp } from '../types'

let rows: InboundMail[] = []
let total = 0
let cls = ''
let st = ''
let page = 1
let scanTimer: ReturnType<typeof setInterval> | null = null
const drafts: Record<number, { subject: string; body: string }> = {}

const CLS_NAME: Record<string, string> = { inquiry: '询盘/意向', unsubscribe: '退订', auto: '自动回复', noise: '广告无关' }
const CLS_ICON: Record<string, string> = { inquiry: '💼', unsubscribe: '🚫', auto: '🤖', noise: '🔇' }
const CLS_TAG: Record<string, string> = { inquiry: 'dark-red', unsubscribe: 'dark-orange', auto: 'gray', noise: 'gray' }

export default {
  title: '回信工作台',
  async render(root: HTMLElement) {
    root.innerHTML = `
    <div class="card">
      <div class="row">
        <button class="btn primary" id="scan-btn">📥 扫描收件箱</button>
        <div class="tabs" style="margin:0;border:none" id="cls-tabs">
          ${[['', '全部'], ['inquiry', '💼 询盘/意向'], ['unsubscribe', '🚫 退订'], ['auto', '🤖 自动回复'], ['noise', '🔇 广告无关']].map(([v, l]) =>
            `<a data-v="${v}" class="${cls === v ? 'active' : ''}">${l}</a>`).join('')}
        </div>
        <select class="input" id="st-sel" style="width:120px">
          <option value="">全部状态</option><option value="pending" ${st === 'pending' ? 'selected' : ''}>待处理</option><option value="done" ${st === 'done' ? 'selected' : ''}>已处理</option>
        </select>
        <span class="dim" id="scan-st"></span>
        <span class="tag orange" style="margin-left:auto">自动开启：每日定时扫描（自动驾驶）；询盘自动生成回复草稿，发送前人工确认</span>
      </div>
    </div>
    <div id="list"></div>
    <div class="pager" id="pager"></div>`

    function draftOf(m: InboundMail) {
      if (!drafts[m.id]) {
        try { drafts[m.id] = JSON.parse(m.draft_reply || '{}') } catch { drafts[m.id] = { subject: '', body: '' } }
        if (!drafts[m.id]) drafts[m.id] = { subject: '', body: '' }
      }
      return drafts[m.id]
    }

    async function load() {
      const d = await get<ListResp<InboundMail>>('/inbox', { status: st, classification: cls, page, size: 20 })
      rows = d.items; total = d.total
      render()
    }

    function render() {
      const list = document.getElementById('list')!
      if (!rows.length) {
        list.innerHTML = '<div class="card"><div class="empty">暂无来信。点「扫描收件箱」拉取最近 7 天的新邮件并自动分类</div></div>'
        ;(document.getElementById('pager') as HTMLElement).innerHTML = ''
        return
      }
      list.innerHTML = rows.map(m => {
        const d = draftOf(m)
        const editable = m.classification === 'inquiry' && m.status === 'pending'
        return `<div class="card" style="margin-bottom:12px"><div class="mail-card">
          <div class="m-ico ${m.classification}">${CLS_ICON[m.classification]}</div>
          <div style="flex:1;min-width:0">
            <div class="row" style="flex-wrap:wrap">
              <b style="font-size:14px">${esc(m.subject || '(无主题)')}</b>
              <span class="tag ${CLS_TAG[m.classification]}">${CLS_NAME[m.classification]}</span>
              ${m.status === 'done' ? '<span class="tag green">已处理</span>' : m.status === 'ignored' ? '<span class="tag gray">已忽略</span>' : ''}
              <span class="dim">${fmtDT(m.created_at)}</span>
            </div>
            <div class="dim" style="margin-top:4px">${esc(m.from_name || m.from_email)}${m.company ? ` <span class="tag blue">${esc(m.company)}</span>` : '（未匹配到线索池）'}</div>
            ${m.intent ? `<div class="intent">🧠 ${esc(m.intent)}</div>` : ''}
            <div class="snippet">${esc((m.snippet || '').slice(0, 220))}${(m.snippet || '').length > 220 ? '…' : ''}</div>
            ${editable && d.body ? `
              <div style="margin-top:10px;border-top:1px dashed var(--line);padding-top:10px">
                <div style="font-weight:600;margin-bottom:6px">✍️ AI 回复草稿（请审核修改后发送）</div>
                <input class="input" data-ds="${m.id}" value="${esc(d.subject || '')}" style="margin-bottom:8px" placeholder="回复主题" />
                <textarea class="input" rows="6" data-db="${m.id}" placeholder="回复正文">${esc(d.body || '')}</textarea>
                <div class="row" style="margin-top:10px">
                  <button class="btn primary" data-reply="${m.id}">📨 确认发送回复</button>
                  <button class="btn" data-ignore="${m.id}">暂不处理</button>
                </div>
              </div>` : editable ? `
              <div class="row" style="margin-top:10px">
                <button class="btn sm" data-redraft="${m.id}">🔄 生成回复草稿</button>
                <button class="btn sm" data-ignore="${m.id}">暂不处理</button>
              </div>` : m.status === 'pending' ? `
              <div class="row" style="margin-top:10px">
                ${m.classification === 'unsubscribe' ? `<button class="btn plain-danger sm" data-black="${m.id}">🚫 确认退订：加入抑制列表并拉黑</button>` : `<button class="btn sm" data-ignore="${m.id}">忽略</button><button class="btn plain-danger sm" data-black="${m.id}">拉黑此邮箱</button>`}
              </div>` : ''}
          </div>
        </div></div>`
      }).join('')
      const pages = Math.max(1, Math.ceil(total / 20))
      const pager = document.getElementById('pager') as HTMLElement
      pager.innerHTML = total > 20 ? `<span>共 ${total} 封</span>` + Array.from({ length: pages }, (_, i) => `<button class="${page === i + 1 ? 'cur' : ''}" data-p="${i + 1}">${i + 1}</button>`).join('') : ''
      bind()
    }

    function bind() {
      document.getElementById('list')!.querySelectorAll('[data-ds]').forEach(i => {
        i.addEventListener('input', e => { drafts[Number((e.target as HTMLElement).dataset.ds)].subject = (e.target as HTMLInputElement).value })
      })
      document.getElementById('list')!.querySelectorAll('[data-db]').forEach(i => {
        i.addEventListener('input', e => { drafts[Number((e.target as HTMLElement).dataset.db)].body = (e.target as HTMLTextAreaElement).value })
      })
      document.getElementById('list')!.querySelectorAll('[data-reply]').forEach(b => {
        b.addEventListener('click', async e => {
          const id = Number((e.target as HTMLElement).dataset.reply)
          const d = drafts[id]
          if (!d.body?.trim()) return toast('回复内容为空', 'warning')
          ;(e.target as HTMLButtonElement).disabled = true
          const r = await post<{ ok: boolean; msg: string }>(`/inbox/${id}/reply`, { subject: d.subject, content: d.body })
          r.ok ? toast(r.msg) : toast(r.msg, 'error')
          if (r.ok) load()
        })
      })
      document.getElementById('list')!.querySelectorAll('[data-redraft]').forEach(b => {
        b.addEventListener('click', async e => {
          const id = Number((e.target as HTMLElement).dataset.redraft)
          const r = await post<{ ok: boolean; msg: string; draft?: string }>(`/inbox/${id}/redraft`)
          if (!r.ok) return toast(r.msg, 'warning')
          drafts[id] = JSON.parse(r.draft!)
          const m = rows.find(x => x.id === id)
          if (m) m.draft_reply = r.draft!
          toast('草稿已重新生成')
          render()
        })
      })
      document.getElementById('list')!.querySelectorAll('[data-ignore]').forEach(b => {
        b.addEventListener('click', async e => {
          await post(`/inbox/${Number((e.target as HTMLElement).dataset.ignore)}/ignore`)
          toast('已忽略', 'info')
          load()
        })
      })
      document.getElementById('list')!.querySelectorAll('[data-black]').forEach(b => {
        b.addEventListener('click', async e => {
          const r = await post<{ ok: boolean; msg: string }>(`/inbox/${Number((e.target as HTMLElement).dataset.black)}/blacklist`)
          r.ok ? toast(r.msg) : toast(r.msg, 'warning')
          load()
        })
      })
      document.querySelectorAll('#pager button[data-p]').forEach(b => {
        b.addEventListener('click', () => { page = Number((b as HTMLElement).dataset.p); load() })
      })
    }

    function setScanStatus(s: InboxScanStatus) {
      const elx = document.getElementById('scan-st') as HTMLElement
      if (s.running) elx.innerHTML = `<span style="color:#d48806">${esc(s.msg)} (${s.scanned})</span>`
      else elx.innerHTML = s.msg ? `<span class="tag gray">${esc(s.msg)}</span>` : ''
    }

    document.getElementById('scan-btn')!.addEventListener('click', async () => {
      const r = await post<{ ok: boolean; msg: string }>('/inbox/scan')
      if (!r.ok) return toast(r.msg, 'warning')
      toast(r.msg)
      if (scanTimer) clearInterval(scanTimer)
      scanTimer = setInterval(async () => {
        const s = await get<InboxScanStatus>('/inbox/scan-status')
        setScanStatus(s)
        if (!s.running) {
          if (scanTimer) clearInterval(scanTimer)
          load()
          toast(s.msg || '扫描完成')
        }
      }, 4000)
    })
    document.querySelectorAll('#cls-tabs a').forEach(a => {
      a.addEventListener('click', () => {
        cls = (a as HTMLElement).dataset.v!
        page = 1
        document.querySelectorAll('#cls-tabs a').forEach(x => x.classList.toggle('active', x === a))
        load()
      })
    })
    document.getElementById('st-sel')!.addEventListener('change', e => {
      st = (e.target as HTMLSelectElement).value
      page = 1
      load()
    })

    await load()
    try { setScanStatus(await get<InboxScanStatus>('/inbox/scan-status')) } catch {}
    return () => { if (scanTimer) clearInterval(scanTimer) }
  },
}
