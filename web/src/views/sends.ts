/** 发送记录页（发送队列 + 记录 + SMTP/IMAP 配置 + 抑制列表） */
import { get, post, del, download } from '../api'
import { esc, openDlg, toast, confirmBox, fmtDT } from '../ui'
import type { SendLog, SendQueueItem, SendCfg, SendBatchStatus, SuppressionItem, ListResp } from '../types'

let rows: SendLog[] = []
let total = 0
let page = 1
let queue: SendQueueItem[] = []
const sel = new Set<number>()
const evNames: Record<string, string> = { open: '👀 打开', click_exit: '🖱️ 点击出口', click_import: '🖱️ 点击进口' }
let sendTimer: ReturnType<typeof setInterval> | null = null

export default {
  title: '发送记录',
  async render(root: HTMLElement) {
    root.innerHTML = `
    <div class="card">
      <div class="row" style="margin-bottom:12px">
        <button class="btn primary" id="send-btn" disabled>📧 批量发送选中(0)</button>
        <button class="btn" id="cfg-btn">⚙️ 企业邮箱配置</button>
        <span class="tag orange">安全阀：仅发「文案已确认 + 邮箱有效/存疑」· 日上限 <b id="cap-txt">80</b> 封 · 随机间隔6-12s</span>
        <span class="dim" id="send-st" style="margin-left:auto"></span>
      </div>
      <div id="queue-box"></div>
    </div>
    <div class="card">
      <div class="card-h">📧 发送记录</div>
      <div class="tbl-wrap"><table class="tbl" id="log-tbl">
        <thead><tr><th>客户</th><th>发送邮箱</th><th>邮件主题</th><th>追踪</th><th>状态</th><th>时间</th></tr></thead>
        <tbody></tbody>
      </table></div>
      <div class="empty" id="log-empty" style="display:none">暂无发送记录</div>
      <div class="pager" id="pager"></div>
    </div>
    <div class="card">
      <div class="card-h">🚫 触达抑制列表（退订/退信，发送前强制过滤）· 共 <span id="sup-total">0</span> 个</div>
      <div class="tbl-wrap"><table class="tbl" id="sup-tbl"><tbody></tbody></table></div>
      <div class="empty" id="sup-empty" style="display:none">暂无抑制邮箱（客户退订、退信后自动加入，发送时强制跳过）</div>
    </div>`

    async function loadCfg() {
      const cfg = await get<SendCfg>('/send-config')
      ;(document.getElementById('cap-txt') as HTMLElement).textContent = String(cfg.daily_cap || 80)
      ;(document.getElementById('cfg-btn') as HTMLElement).textContent =
        `⚙️ 企业邮箱配置（${cfg.configured ? '已配置' : '未配置'}）`
      return cfg
    }

    async function loadEvents() {
      const sent = rows.filter(r => r.status === 'sent').slice(0, 15)
      await Promise.all(sent.map(async r => {
        try {
          const d = await get<{ items: { event: string }[] }>(`/send-events/${r.id}`)
          const cell = root.querySelector(`[data-ev="${r.id}"]`) as HTMLElement | null
          if (cell && d.items.length) cell.textContent = d.items.map(e => evNames[e.event] || e.event).join(' / ')
        } catch {}
      }))
    }

    async function load() {
      const d = await get<ListResp<SendLog>>('/sends', { page, size: 15 })
      rows = d.items; total = d.total
      const tbody = root.querySelector('#log-tbl tbody')!
      tbody.innerHTML = rows.map(r => `<tr>
        <td><b>${esc(r.company)}</b></td>
        <td>${esc(r.email)}</td>
        <td>${esc(r.subject)}</td>
        <td class="dim" data-ev="${r.id}">—</td>
        <td><span class="tag ${r.status === 'sent' ? 'green' : r.status === 'bounce' ? 'red' : 'blue'}">${{ sent: '已发送', bounce: '退信', reply: '已回复' }[r.status] || r.status}</span></td>
        <td class="dim">${fmtDT(r.sent_at)}</td>
      </tr>`).join('')
      ;(document.getElementById('log-empty') as HTMLElement).style.display = rows.length ? 'none' : ''
      const pages = Math.max(1, Math.ceil(total / 15))
      ;(root.querySelector('#pager') as HTMLElement).innerHTML = total > 15
        ? `<span>共 ${total} 条</span>` + Array.from({ length: pages }, (_, i) => `<button class="${page === i + 1 ? 'cur' : ''}" data-p="${i + 1}">${i + 1}</button>`).join('')
        : ''
      root.querySelectorAll('#pager button[data-p]').forEach(b => {
        b.addEventListener('click', () => { page = Number((b as HTMLElement).dataset.p); load() })
      })
      loadEvents()
      loadQueue()
    }

    async function loadQueue() {
      const d = await get<{ items: SendQueueItem[] }>('/send-queue')
      queue = d.items
      const box = document.getElementById('queue-box') as HTMLElement
      if (!queue.length) {
        box.innerHTML = '<div class="alert success" style="margin:0">待发送队列为空：没有「已确认文案 + 有效邮箱」等待发送的客户（生成文案→人工确认后，队列自动出现）</div>'
        return
      }
      box.innerHTML = `<div class="tbl-wrap"><table class="tbl">
        <thead><tr><th style="width:40px"><input type="checkbox" class="checkbox" id="sel-all"></th><th>待发送客户</th><th>邮箱</th><th>已确认主题</th><th>邮箱状态</th></tr></thead>
        <tbody>${queue.map(q => `<tr>
          <td><input type="checkbox" class="checkbox" data-sel="${q.copy_id}" ${sel.has(q.copy_id) ? 'checked' : ''}></td>
          <td>${esc(q.company)}</td><td>${esc(q.email)}</td><td>${esc(q.subject)}</td>
          <td><span class="tag ${q.email_valid === 'valid' ? 'green' : 'orange'}">${q.email_valid === 'valid' ? '✅ 有效' : '🟡 存疑'}</span></td>
        </tr>`).join('')}</tbody></table></div>`
      const upd = () => {
        const btn = document.getElementById('send-btn') as HTMLButtonElement
        btn.textContent = `📧 批量发送选中(${sel.size})`
        btn.disabled = sel.size === 0
      }
      box.querySelector('#sel-all')!.addEventListener('change', e => {
        const on = (e.target as HTMLInputElement).checked
        sel.clear()
        if (on) queue.forEach(q => sel.add(q.copy_id))
        box.querySelectorAll('[data-sel]').forEach(c => ((c as HTMLInputElement).checked = on))
        upd()
      })
      box.querySelectorAll('[data-sel]').forEach(c => {
        c.addEventListener('change', e => {
          const id = Number((e.target as HTMLElement).dataset.sel)
          ;(e.target as HTMLInputElement).checked ? sel.add(id) : sel.delete(id)
          upd()
        })
      })
      upd()
    }

    document.getElementById('send-btn')!.addEventListener('click', async () => {
      if (!sel.size) return toast('请先勾选要发送的记录', 'warning')
      if (!(await confirmBox(`确认发送 ${sel.size} 封开发信？`, '仅发送「文案已确认 + 邮箱有效/存疑」的记录，随机间隔 6-12 秒，可随时关闭页面（后台继续）'))) return
      const d = await post<{ ok: boolean; msg: string }>('/send-batch/v2', Array.from(sel))
      if (!d.ok) return toast(d.msg, 'warning')
      toast(d.msg)
      sel.clear()
      if (sendTimer) clearInterval(sendTimer)
      sendTimer = setInterval(async () => {
        const s = await get<SendBatchStatus>('/send-batch/status')
        ;(document.getElementById('send-st') as HTMLElement).innerHTML =
          s.running ? `<span style="color:#d48806">${esc(s.current)} (${s.sent}/${s.total}${s.failed ? '，失败' + s.failed : ''})</span>` : ''
        if (!s.running) {
          if (sendTimer) clearInterval(sendTimer)
          load()
          toast(`发送完成：成功 ${s.sent}，失败 ${s.failed}`)
        }
      }, 5000)
    })

    document.getElementById('cfg-btn')!.addEventListener('click', async () => {
      const cfg = await loadCfg()
      const { box, close } = openDlg('⚙️ 企业邮箱 SMTP/IMAP 配置', 540)
      box.insertAdjacentHTML('beforeend', `
        <div class="form-row">
          <div style="flex:2"><div class="field"><label>SMTP 服务器</label><input class="input" id="c-host" value="${esc(cfg.smtp_host)}" placeholder="smtp.exmail.qq.com" /></div></div>
          <div><div class="field"><label>端口</label><input class="input" id="c-port" type="number" value="${cfg.smtp_port || 465}" /></div></div>
        </div>
        <div class="field"><label>邮箱账号</label><input class="input" id="c-user" value="${esc(cfg.smtp_user)}" placeholder="sales@yourcompany.com" /></div>
        <div class="field"><label>密码/授权码</label><input class="input" id="c-pass" type="password" placeholder="${cfg.smtp_pass ? '已保存，留空则不修改' : '企业邮箱密码或专用授权码'}" /></div>
        <div class="form-row">
          <div class="field"><label>发件人显示</label><input class="input" id="c-from" value="${esc(cfg.smtp_from)}" placeholder="默认同邮箱账号" /></div>
          <div><div class="field"><label>每日发送上限（封）</label><input class="input" id="c-cap" type="number" value="${cfg.daily_cap || 80}" /></div></div>
        </div>
        <div style="font-weight:600;color:var(--brand);margin:6px 0 10px">📬 收信（IMAP · 回信工作台用，不填则复用上方账号密码）</div>
        <div class="form-row">
          <div style="flex:2"><div class="field"><label>IMAP 服务器</label><input class="input" id="c-ihost" value="${esc(cfg.imap_host || 'imap.exmail.qq.com')}" placeholder="imap.exmail.qq.com" /></div></div>
          <div><div class="field"><label>端口</label><input class="input" id="c-iport" type="number" value="${cfg.imap_port || 993}" /></div></div>
        </div>
        <div class="field"><label>收信账号</label><input class="input" id="c-iuser" value="${esc(cfg.imap_user || cfg.smtp_user || '')}" placeholder="默认同发件邮箱" /></div>
        <div class="field"><label>收信密码/授权码</label><input class="input" id="c-ipass" type="password" placeholder="${cfg.imap_configured ? '已配置，留空则不修改' : '同 SMTP 密码可留空'}" /></div>
        <div class="alert info">腾讯企业邮需在管理后台开启 IMAP 服务；收信用于回信工作台的自动分类与退订处理</div>
        <div class="alert success" id="c-test-result" style="display:none"></div>
        <div class="row" style="margin-bottom:10px">
          <input class="input" id="c-test-to" placeholder="接收测试邮件的地址（默认发给自己）" style="flex:1" />
          <button class="btn success" id="c-sendtest">📨 发送真实测试邮件</button>
        </div>
        <div class="dlg-foot">
          <button class="btn" id="c-test">测试连接</button>
          <button class="btn primary" id="c-save">保存配置</button>
        </div>`)
      const collect = () => ({
        smtp_host: (box.querySelector('#c-host') as HTMLInputElement).value.trim(),
        smtp_port: Number((box.querySelector('#c-port') as HTMLInputElement).value) || 465,
        smtp_user: (box.querySelector('#c-user') as HTMLInputElement).value.trim(),
        smtp_pass: (box.querySelector('#c-pass') as HTMLInputElement).value,
        smtp_from: (box.querySelector('#c-from') as HTMLInputElement).value.trim(),
        daily_cap: Number((box.querySelector('#c-cap') as HTMLInputElement).value) || 80,
        imap_host: (box.querySelector('#c-ihost') as HTMLInputElement).value.trim() || 'imap.exmail.qq.com',
        imap_port: Number((box.querySelector('#c-iport') as HTMLInputElement).value) || 993,
        imap_user: (box.querySelector('#c-iuser') as HTMLInputElement).value.trim(),
        imap_pass: (box.querySelector('#c-ipass') as HTMLInputElement).value,
      })
      box.querySelector('#c-test')!.addEventListener('click', async () => {
        await post('/send-config', collect())
        const r = await post<{ ok: boolean; msg: string }>('/send-config/test')
        const elx = box.querySelector('#c-test-result') as HTMLElement
        elx.style.display = ''
        elx.className = `alert ${r.ok ? 'success' : 'error'}`
        elx.textContent = r.msg
        if (r.ok) toast('✅ 测试成功')
      })
      box.querySelector('#c-sendtest')!.addEventListener('click', async () => {
        await post('/send-config', collect())
        const r = await post<{ ok: boolean; msg: string }>('/send-config/send-test', { to: (box.querySelector('#c-test-to') as HTMLInputElement).value || undefined })
        const elx = box.querySelector('#c-test-result') as HTMLElement
        elx.style.display = ''
        elx.className = `alert ${r.ok ? 'success' : 'error'}`
        elx.textContent = r.msg
        r.ok ? toast('✅ 测试邮件已发送') : toast(r.msg, 'error')
      })
      box.querySelector('#c-save')!.addEventListener('click', async () => {
        await post('/send-config', collect())
        toast('已保存')
        close()
        loadCfg()
      })
    })

    async function loadSup() {
      const d = await get<ListResp<SuppressionItem>>('/suppression')
      ;(document.getElementById('sup-total') as HTMLElement).textContent = String(d.total)
      const tbody = root.querySelector('#sup-tbl tbody')!
      const REASON: Record<string, string> = { unsubscribe: '退订', bounce: '退信', complaint: '投诉', manual: '手动' }
      const RTAG: Record<string, string> = { unsubscribe: 'orange', bounce: 'red', complaint: 'red' }
      tbody.innerHTML = d.items.map(s => `<tr>
        <td style="min-width:220px">${esc(s.email)}</td>
        <td><span class="tag ${RTAG[s.reason] || 'gray'}">${REASON[s.reason] || esc(s.reason)}</span></td>
        <td class="dim" style="width:160px">${fmtDT(s.created_at)}</td>
        <td style="width:100px"><button class="btn link danger" data-del="${s.id}">移除</button></td>
      </tr>`).join('')
      ;(document.getElementById('sup-empty') as HTMLElement).style.display = d.items.length ? 'none' : ''
      tbody.querySelectorAll('[data-del]').forEach(b => {
        b.addEventListener('click', async e => {
          const id = Number((e.target as HTMLElement).dataset.del)
          if (!(await confirmBox('移除后该邮箱将重新参与发送？'))) return
          await del(`/suppression/${id}`)
          toast('已移除')
          loadSup()
        })
      })
    }
    // 下载模板按钮占位（当前页无导入；保留下载能力给导入对话框用）
    void download

    await load()
    await loadCfg()
    await loadSup()
    return () => { if (sendTimer) clearInterval(sendTimer) }
  },
}
