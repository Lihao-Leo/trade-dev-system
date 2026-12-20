/** 采集任务页 */
import { get, post } from '../api'
import { esc, openDlg, toast } from '../ui'
import type { CollectTask, ListResp } from '../types'

const ST: Record<string, string> = { done: '完成', running: '运行中', failed: '失败', breaker: '熔断' }
const ST_TAG: Record<string, string> = { done: 'dark-green', running: 'dark', failed: 'dark-red', breaker: 'dark-orange' }
const CHANNELS = ['搜索发现', '货运展会', '货运全球网', '探迹', '政采网', '招投标', '企业名录', '跨境魔方']
const INDUSTRIES = ['电子元器件','机械设备','纺织服装','五金工具','汽配','家居用品','LED照明','包装材料','医疗器械','化工原料']
const PROVINCES = ['苏州','宁波','东莞','佛山','青岛','无锡','泉州','温州','台州','常州']
let pollTimer: ReturnType<typeof setInterval> | null = null

export default {
  title: '采集任务',
  async render(root: HTMLElement) {
    root.innerHTML = `
    <div class="card">
      <div class="row">
        <button class="btn primary" id="new-btn">＋ 新建采集任务</button>
        <span class="dim" id="stat"></span>
        <span class="tag orange" style="margin-left:auto">频率纪律：探迹≥10s · 政采网≥25s · 名录≥15s · 连续3次失败当日熔断（代码级强制）</span>
      </div>
    </div>
    <div class="card"><div class="tline" id="list"></div><div class="empty" id="empty" style="display:none">暂无任务</div></div>`

    async function load() {
      const d = await get<ListResp<CollectTask>>('/tasks')
      const rows = d.items
      ;(document.getElementById('stat') as HTMLElement).textContent =
        `今日任务 ${rows.length} · 成功 ${rows.filter(r => r.status === 'done').length} · 熔断 ${rows.filter(r => r.status === 'breaker').length}`
      const list = document.getElementById('list')!
      list.innerHTML = rows.map(t => `
        <div class="tline-item ${t.status === 'done' ? 'success' : t.status === 'running' ? 'primary' : t.status === 'failed' ? 'danger' : 'warning'}">
          <div class="dim">${esc((t.created_at || '').slice(0, 16).replace('T', ' '))}</div>
          <div class="t-card">
            <div class="t-head">
              <span class="tag dark">${esc(t.channel)}</span>
              <b>${esc(t.keyword)}</b>
              <span class="tag ${ST_TAG[t.status]}" style="margin-left:auto">${ST[t.status] || esc(t.status)}</span>
            </div>
            <div class="t-msg">💬 ${esc(t.msg)}</div>
            ${t.status === 'done' ? `<div class="t-result">✨ 新增线索 <b style="color:var(--green)">${t.new_leads}</b> 条</div>` : ''}
          </div>
        </div>`).join('')
      ;(document.getElementById('empty') as HTMLElement).style.display = rows.length ? 'none' : ''
    }

    document.getElementById('new-btn')!.addEventListener('click', () => {
      const { box, close } = openDlg('新建采集任务', 480)
      box.insertAdjacentHTML('beforeend', `
        <div class="field"><label>渠道</label><select class="input" id="t-channel">
          ${CHANNELS.map(c => `<option value="${esc(c)}" ${c === '招投标' ? 'disabled' : ''}>${esc(c)}</option>`).join('')}
        </select></div>
        <div class="field" id="t-ind-f"><label>行业</label><select class="input" id="t-ind">
          ${INDUSTRIES.map(i => `<option>${esc(i)}</option>`).join('')}</select></div>
        <div class="field" id="t-prov-f"><label>地区</label><select class="input" id="t-prov">
          ${PROVINCES.map(p => `<option>${esc(p)}</option>`).join('')}</select></div>
        <div class="field" id="t-kw-f" style="display:none"><label>搜索词</label><input class="input" id="t-kw" placeholder="如：机械设备 外贸" /></div>
        <div class="alert warning" id="t-breaker" style="display:none">招投标渠道今日已熔断（连续3次频控429），明日自动恢复或到渠道页手动重置</div>
        <div class="dlg-foot"><button class="btn" id="t-cancel">取消</button><button class="btn primary" id="t-ok">创建</button></div>`)
      const chSel = box.querySelector('#t-channel') as HTMLSelectElement
      const syncUI = () => {
        const isSearch = chSel.value === '搜索发现'
        const isGla = chSel.value === '货运全球网'
        ;(box.querySelector('#t-ind-f') as HTMLElement).style.display = isSearch ? '' : 'none'
        ;(box.querySelector('#t-prov-f') as HTMLElement).style.display = isSearch ? '' : 'none'
        ;(box.querySelector('#t-kw-f') as HTMLElement).style.display = (isSearch || isGla) ? 'none' : ''
        ;(box.querySelector('#t-breaker') as HTMLElement).style.display = chSel.value === '招投标' ? '' : 'none'
      }
      chSel.addEventListener('change', syncUI)
      syncUI()
      box.querySelector('#t-cancel')!.addEventListener('click', close)
      box.querySelector('#t-ok')!.addEventListener('click', async () => {
        const ch = chSel.value
        if (ch === '搜索发现') {
          const industry = encodeURIComponent((box.querySelector('#t-ind') as HTMLSelectElement).value)
          const province = encodeURIComponent((box.querySelector('#t-prov') as HTMLSelectElement).value)
          const d = await post(`/tasks/${ch}/run`, undefined, { industry, province })
          if (!d.ok) return toast(d.msg, 'warning')
          close()
          toast('搜索发现已启动（Serper 谷歌查询）')
          if (pollTimer) clearInterval(pollTimer)
          pollTimer = setInterval(load, 5000)
          setTimeout(() => { if (pollTimer) clearInterval(pollTimer); load() }, 30000)
          return
        }
        if (ch === '货运全球网') {
          const d = await post(`/tasks/${ch}/run`)
          if (!d.ok) return toast(d.msg, 'warning')
          close()
          toast('货运全球网询盘同步已启动（结果进「航线狙击」页情报流）')
          if (pollTimer) clearInterval(pollTimer)
          pollTimer = setInterval(load, 5000)
          setTimeout(() => { if (pollTimer) clearInterval(pollTimer); load() }, 60000)
          return
        }
        const kw = (box.querySelector('#t-kw') as HTMLInputElement).value.trim()
        if (!kw) return toast('请输入搜索词', 'warning')
        if (ch === '探迹') {
          const d = await post(`/tasks/${ch}/run`, undefined, { keyword: encodeURIComponent(kw), max_cards: 10 })
          if (!d.ok) return toast(d.msg, 'warning')
          close()
          toast('真实采集已启动，浏览器窗口将自动弹出，请勿关闭')
          if (pollTimer) clearInterval(pollTimer)
          pollTimer = setInterval(load, 6000)
        } else {
          await post('/tasks', { channel: ch, keyword: kw })
          toast('任务已登记（该渠道演示模式）')
          close(); load()
        }
      })
    })

    await load()
    return () => { if (pollTimer) clearInterval(pollTimer) }
  },
}
