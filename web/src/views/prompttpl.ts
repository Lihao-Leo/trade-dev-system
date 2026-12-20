/** 触达策略库（提示词模板） */
import { get, post, put, del } from '../api'
import { esc, confirmBox, toast } from '../ui'
import type { PromptTpl, ListResp } from '../types'

let list: PromptTpl[] = []
let cur: Partial<PromptTpl> = {}

export default {
  title: '触达策略库',
  async render(root: HTMLElement) {
    root.innerHTML = `
    <div class="cols-3-9">
      <div class="card">
        <div class="card-h">🎯 触达策略库</div>
        <div id="tpl-list"></div>
        <button class="btn" id="new-btn" style="width:100%;justify-content:center;margin-top:10px">＋ 新建策略</button>
      </div>
      <div class="card" id="editor"><div class="empty">从左侧选择一个策略进行编辑</div></div>
    </div>`

    async function load() {
      const d = await get<ListResp<PromptTpl>>('/prompt-templates')
      list = d.items
      renderList()
      if (!cur.id && list.length) pick(list.find(t => t.is_active) || list[0])
    }

    function renderList() {
      const box = root.querySelector('#tpl-list') as HTMLElement
      box.innerHTML = list.map(t => `
        <div class="tpl-item ${cur.id === t.id ? 'active' : ''}" data-id="${t.id}">
          <div class="row" style="gap:8px;flex-wrap:nowrap">
            <b>${esc(t.name)}</b>
            ${t.is_active ? '<span class="tag dark-green">● 启用中</span>' : ''}
            <span class="tag gray">${esc(t.scene)}</span>
          </div>
          <div class="dim" style="margin-top:4px">更新：${esc((t.updated_at || '').slice(0, 16).replace('T', ' '))}</div>
        </div>`).join('')
      box.querySelectorAll('.tpl-item').forEach(item => {
        item.addEventListener('click', () => pick(list.find(t => t.id === Number((item as HTMLElement).dataset.id))!))
      })
    }

    function pick(t: PromptTpl) {
      cur = { ...t }
      renderList()
      renderEditor()
    }

    function renderEditor() {
      const ed = root.querySelector('#editor') as HTMLElement
      if (!cur.id) { ed.innerHTML = '<div class="empty">从左侧选择一个策略进行编辑</div>'; return }
      ed.innerHTML = `
        <div class="card-h"><span>编辑：${esc(cur.name || '')}</span>
          <span class="row">
            ${!cur.is_active ? '<button class="btn success sm" id="activate">启用此策略</button>' : ''}
            <button class="btn plain-danger sm" id="del" ${list.length <= 1 ? 'disabled' : ''}>删除</button>
          </span></div>
        <div class="form-row">
          <div class="field"><label>策略名称</label><input class="input" id="e-name" value="${esc(cur.name || '')}" /></div>
          <div class="field"><label>适用场景</label><input class="input" id="e-scene" value="${esc(cur.scene || '')}" placeholder="如：机械设备首触达 / 老客户二次触达" /></div>
        </div>
        <div class="field"><label>System 提示词（角色设定 + 合规硬规则）</label><textarea class="input" id="e-system" rows="7">${esc(cur.system || '')}</textarea></div>
        <div class="field"><label>User 模板（变量：{company} {contact} {title} {industry} {province} {send_count} {selling_points}）</label><textarea class="input" id="e-tpl" rows="8">${esc(cur.user_template || '')}</textarea></div>
        <div class="field"><label>我方卖点</label><textarea class="input" id="e-points" rows="4">${esc(cur.selling_points || '')}</textarea></div>
        <div class="field"><label style="color:var(--brand);font-weight:600">📧 邮件尾部按钮与追踪（千人千面CTA）</label></div>
        <div class="form-row">
          <div class="field"><label>「了解更多出口 →」落地页</label><input class="input" id="e-exit" value="${esc(cur.cta_exit_url || '')}" placeholder="https://www.shafob.cn/" /></div>
          <div class="field"><label>「了解更多进口 →」落地页</label><input class="input" id="e-import" value="${esc(cur.cta_import_url || '')}" placeholder="https://www.import-580.cn/" /></div>
        </div>
        <div class="field"><label>追踪域名（客户点击链接显示的域名，部署上云后改为正式域名）</label><input class="input" id="e-track" value="${esc(cur.track_base || '')}" placeholder="http://124.222.168.42:8000" /></div>
        <div class="alert info">发出的每封邮件尾部自动带这两个按钮：客户点击 → 系统记录（哪封邮件/哪个客户/哪个按钮）→ 跳转落地页。发送时按「当前启用策略」的链接执行。</div>
        <div class="row">
          <button class="btn primary" id="save">💾 保存修改</button>
          <span class="dim">保存只更新内容；要生效需点「启用此策略」</span>
        </div>`
      const collect = (): Partial<PromptTpl> => ({
        name: (ed.querySelector('#e-name') as HTMLInputElement).value,
        scene: (ed.querySelector('#e-scene') as HTMLInputElement).value,
        system: (ed.querySelector('#e-system') as HTMLTextAreaElement).value,
        user_template: (ed.querySelector('#e-tpl') as HTMLTextAreaElement).value,
        selling_points: (ed.querySelector('#e-points') as HTMLTextAreaElement).value,
        cta_exit_url: (ed.querySelector('#e-exit') as HTMLInputElement).value,
        cta_import_url: (ed.querySelector('#e-import') as HTMLInputElement).value,
        track_base: (ed.querySelector('#e-track') as HTMLInputElement).value,
      })
      ed.querySelector('#save')!.addEventListener('click', async () => {
        Object.assign(cur, collect())
        await put(`/prompt-templates/${cur.id}`, cur)
        toast('已保存')
        load()
      })
      ed.querySelector('#activate')!.addEventListener('click', async () => {
        const d = await post<{ msg: string }>(`/prompt-templates/${cur.id}/activate`)
        toast(d.msg)
        load()
      })
      ed.querySelector('#del')!.addEventListener('click', async () => {
        if (!(await confirmBox('确定删除该策略？'))) return
        const d = await del<{ ok: boolean; msg?: string }>(`/prompt-templates/${cur.id}`)
        if (!d.ok) return toast(d.msg || '删除失败', 'warning')
        cur = {}
        toast('已删除')
        load()
      })
    }

    root.querySelector('#new-btn')!.addEventListener('click', async () => {
      const d = await post<{ id: number }>('/prompt-templates', { name: '新触达策略', scene: '通用触达' })
      toast('已创建，请编辑内容后启用')
      await load()
      pick(list.find(t => t.id === d.id)!)
    })

    await load()
  },
}
