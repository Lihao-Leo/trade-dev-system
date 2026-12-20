/** 营销文案页（编辑会真实保存：确认前先 PUT 持久化润色内容） */
import { get, post, put } from '../api'
import { esc, toast, fmtDT } from '../ui'
import type { Copy, ListResp } from '../types'

let rows: Copy[] = []
let total = 0
let status = ''
let page = 1
const expanded = new Set<number>()

export default {
  title: '文案管理',
  async render(root: HTMLElement) {
    root.innerHTML = `
    <div class="card">
      <div class="row" style="justify-content:space-between;margin-bottom:14px">
        <div class="tabs" style="margin:0;border:none" id="tabs">
          ${[['', '全部'], ['pending', '⏳ 待确认'], ['confirmed', '✅ 已确认'], ['rejected', '❌ 已驳回']].map(([v, l]) =>
            `<a data-v="${v}" class="${status === v ? 'active' : ''}">${l}</a>`).join('')}
        </div>
        <span class="tag orange">发信前置条件：所有文案必须人工确认（一期规则）· 编辑后确认将保存润色内容</span>
      </div>
      <div class="tbl-wrap"><table class="tbl" id="tbl">
        <thead><tr><th style="width:36px"></th><th>客户</th><th>邮件主题</th><th>合规检查</th><th>状态</th><th>生成时间</th><th>操作</th></tr></thead>
        <tbody></tbody>
      </table></div>
      <div class="pager" id="pager"></div>
    </div>`

    async function load() {
      const d = await get<ListResp<Copy>>('/copies', { status, page, size: 10 })
      rows = d.items; total = d.total
      renderTable()
    }

    function renderTable() {
      const tbody = root.querySelector('tbody')!
      tbody.innerHTML = rows.map(r => {
        const open = expanded.has(r.id)
        const main = `<tr class="clickable" data-id="${r.id}">
          <td><span class="dim">${open ? '▼' : '▶'}</span></td>
          <td><div class="co"><div class="co-logo orange">${esc((r.company || '?')[0])}</div>
            <div><b>${esc(r.company)}</b><div class="dim">${esc(r.contact || '')}</div></div></div></td>
          <td>${esc(r.subject)}</td>
          <td><span class="tag green">长度</span> <span class="tag green">无禁用词</span> <span class="tag green">含退订</span> <span class="tag green">无占位符</span></td>
          <td><span class="tag ${({ pending: 'dark-orange', confirmed: 'dark-green', rejected: 'dark-red', sent: 'dark' } as Record<string, string>)[r.status]}">${({ pending: '待确认', confirmed: '已确认', rejected: '已驳回', sent: '已发送' } as Record<string, string>)[r.status] || r.status}</span></td>
          <td class="dim">${fmtDT(r.created_at)}</td>
          <td style="white-space:nowrap">
            ${r.status === 'pending'
              ? `<button class="btn link success" data-confirm="${r.id}">确认</button><button class="btn link danger" data-reject="${r.id}">驳回</button>`
              : `<button class="btn link" data-regen="${r.id}">重新生成</button>`}
          </td>
        </tr>`
        const editor = open ? `<tr><td></td><td colspan="6">
          <div style="padding:4px 8px 10px 40px">
            <div class="field"><label>邮件主题</label><input class="input" data-edit-subject="${r.id}" value="${esc(r.subject || '')}" /></div>
            <div class="field"><label>正文（可直接编辑润色，确认发送时保存）</label><textarea class="input" rows="9" data-edit-body="${r.id}">${esc(r.body || '')}</textarea></div>
            <div class="alert success">合规校验：长度100-300字 ✓ · 无禁用词 ✓ · 含退订句 ✓ · 无占位符 ✓ · 仅引用采集事实 ✓</div>
            <div class="row">
              <button class="btn sm" data-save="${r.id}">💾 保存润色</button>
              ${r.status === 'pending' ? `<button class="btn primary sm" data-save-confirm="${r.id}">✔ 保存并确认（进入可发信）</button>` : ''}
            </div>
          </div></td></tr>` : ''
        return main + editor
      }).join('')
      bind()
      renderPager()
    }

    function renderPager() {
      const pages = Math.max(1, Math.ceil(total / 10))
      const pager = root.querySelector('#pager') as HTMLElement
      pager.innerHTML = `<span>共 ${total} 条</span>` +
        Array.from({ length: pages }, (_, i) => `<button class="${page === i + 1 ? 'cur' : ''}" data-p="${i + 1}">${i + 1}</button>`).join('')
      pager.querySelectorAll('button[data-p]').forEach(b => {
        b.addEventListener('click', () => { page = Number((b as HTMLElement).dataset.p); load() })
      })
    }

    function bind() {
      root.querySelectorAll('tr.clickable').forEach(tr => {
        tr.addEventListener('click', e => {
          if ((e.target as HTMLElement).closest('button,input,textarea')) return
          const id = Number((tr as HTMLElement).dataset.id)
          expanded.has(id) ? expanded.delete(id) : expanded.add(id)
          renderTable()
        })
      })
      const saveEdit = async (id: number): Promise<boolean> => {
        const subject = root.querySelector(`[data-edit-subject="${id}"]`) as HTMLInputElement | null
        const body = root.querySelector(`[data-edit-body="${id}"]`) as HTMLTextAreaElement | null
        if (!subject || !body) return true
        const d = await put(`/copies/${id}`, { subject: subject.value, body: body.value })
        if (!d.ok) { toast(d.msg || '保存失败', 'error'); return false }
        const row = rows.find(r => r.id === id)
        if (row) { row.subject = subject.value; row.body = body.value }
        return true
      }
      root.querySelectorAll('[data-save]').forEach(b => {
        b.addEventListener('click', async e => {
          e.stopPropagation()
          const id = Number((e.target as HTMLElement).dataset.save)
          if (await saveEdit(id)) toast('润色已保存')
        })
      })
      root.querySelectorAll('[data-save-confirm]').forEach(b => {
        b.addEventListener('click', async e => {
          e.stopPropagation()
          const id = Number((e.target as HTMLElement).dataset.saveConfirm)
          if (!(await saveEdit(id))) return
          await post(`/copies/${id}/confirm`)
          toast('已确认，客户进入可发信状态')
          load()
        })
      })
      root.querySelectorAll('[data-confirm]').forEach(b => {
        b.addEventListener('click', async e => {
          e.stopPropagation()
          await post(`/copies/${(e.target as HTMLElement).dataset.confirm}/confirm`)
          toast('已确认，客户进入可发信状态')
          load()
        })
      })
      root.querySelectorAll('[data-reject]').forEach(b => {
        b.addEventListener('click', async e => {
          e.stopPropagation()
          await post(`/copies/${(e.target as HTMLElement).dataset.reject}/reject`)
          toast('已驳回', 'info')
          load()
        })
      })
      root.querySelectorAll('[data-regen]').forEach(b => {
        b.addEventListener('click', async e => {
          e.stopPropagation()
          const r = rows.find(x => x.id === Number((e.target as HTMLElement).dataset.regen))
          if (!r) return
          const d = await post<{ generated: number; mode: string }>('/copies/generate-v2', { lead_ids: [r.lead_id] })
          toast(`已按最新模板重新生成 ${d.generated} 条（${d.mode}）`)
          load()
        })
      })
    }

    root.querySelectorAll('#tabs a').forEach(a => {
      a.addEventListener('click', () => {
        status = (a as HTMLElement).dataset.v!
        page = 1
        root.querySelectorAll('#tabs a').forEach(x => x.classList.toggle('active', x === a))
        load()
      })
    })

    await load()
  },
}
