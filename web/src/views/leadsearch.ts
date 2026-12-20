/** 智能拓客页（AI 一句话拓客 + 参数搜索 + 单家深挖） */
import { get, post } from '../api'
import { esc, toast } from '../ui'
import type { EnrichResult, SmartStatus } from '../types'

const INDUSTRIES = ['电子元器件','机械设备','纺织服装','五金工具','汽配','家居用品','LED照明','包装材料','医疗器械','化工原料','橡胶塑料','仪器仪表','模具','紧固件','轴承','阀门','泵','电机','电线电缆','安防器材','玩具','家具','鞋类','箱包','文具','体育用品','户外用品','宠物用品','母婴用品','乐器']
const PROVINCES = ['全国','苏州','宁波','东莞','佛山','青岛','无锡','泉州','温州','台州','常州','中山','珠海','惠州','嘉兴','绍兴','金华','南通','徐州','烟台','潍坊','洛阳','襄阳','株洲','汕头','揭阳','成都','重庆','武汉','西安','合肥','郑州','石家庄','哈尔滨','长春','大连','厦门','福州','南昌','昆明']
let timer: ReturnType<typeof setInterval> | null = null

export default {
  title: '智能拓客',
  async render(root: HTMLElement) {
    root.innerHTML = `
    <div class="cols-3-9">
      <div>
        <div class="card">
          <div class="card-h">🤖 AI 拓客助手（一句话说清你的目标）</div>
          <textarea class="input" id="goal" rows="4" placeholder="例：帮我找苏州做电子元器件出口的工厂&#10;例：宁波生产汽配的外贸公司&#10;例：广东中山做灯具出口的厂家">帮我找苏州做电子元器件出口的工厂</textarea>
          <button class="btn primary" id="start-btn" style="width:100%;justify-content:center;margin-top:12px">🚀 启动 AI 拓客</button>
          <div class="alert info" style="margin-top:12px;margin-bottom:0">AI 会自动完成：解析目标 → 谷歌搜企业 → 逐家官网核验 → 挖邮箱 → SMTP校验 → 入线索池</div>
          <hr style="border:none;border-top:1px solid var(--line);margin:14px 0" />
          <div class="dim">或直接指定参数：</div>
          <div class="field"><label>行业</label><select class="input" id="q-ind">${INDUSTRIES.map(i => `<option>${esc(i)}</option>`).join('')}</select></div>
          <div class="field"><label>地区（可选可输入）</label><input class="input" id="q-prov" list="prov-list" value="苏州" /><datalist id="prov-list">${PROVINCES.map(p => `<option>${esc(p)}</option>`).join('')}</datalist></div>
          <button class="btn" id="fixed-btn" style="width:100%;justify-content:center">按参数搜索</button>
        </div>
      </div>
      <div>
        <div class="card">
          <div class="card-h">📡 拓客实时过程</div>
          <div class="log-box" id="logs"><div class="dim" style="color:#5a7ba8">输入目标并启动后，这里实时显示 AI 拓客的每一步</div></div>
          <div id="result"></div>
        </div>
        <div class="card">
          <div class="card-h">🔎 企业深挖（输入任意公司名，挖官网/邮箱/电话/地址）</div>
          <div class="row">
            <input class="input" id="dig-name" placeholder="如：上海某某机械设备有限公司" style="flex:1;min-width:220px" />
            <button class="btn primary" id="dig-btn">深挖</button>
          </div>
          <div id="dig-result"></div>
        </div>
      </div>
    </div>`

    let running = false

    function renderLogs(logs: string[]) {
      const box = document.getElementById('logs')!
      box.innerHTML = logs.length
        ? logs.map(l => `<div class="${l.includes('❌') ? 'log-err' : l.includes('✅') || l.includes('🏁') ? 'log-ok' : ''}">${esc(l)}</div>`).join('')
        : '<div class="dim" style="color:#5a7ba8">输入目标并启动后，这里实时显示 AI 拓客的每一步</div>'
      box.scrollTop = box.scrollHeight
    }

    function renderResult(result: SmartStatus['result']) {
      const box = document.getElementById('result')!
      if (!result) { box.innerHTML = ''; return }
      const ok = result.emailed > 0
      box.innerHTML = `<div class="alert ${ok ? 'success' : 'info'}" style="margin:12px 0 0">
        <b>${ok ? `拓客完成：${result.emailed} 家可触达客户已入池` : '本轮未获有效邮箱'}</b><br />
        <span class="dim">发现 ${result.found} 家企业 · 可到「客户线索池 → 有邮箱」查看详情</span>
        <div style="margin-top:8px"><a href="/leads" data-link><button class="btn primary sm">去线索池查看</button></a></div>
      </div>`
    }

    function startPoll() {
      running = true
      renderLogs([]); renderResult(null)
      const btn = document.getElementById('start-btn') as HTMLButtonElement
      btn.textContent = 'AI 拓客进行中…'
      timer = setInterval(async () => {
        const s = await get<SmartStatus>('/smart-search/status')
        renderLogs(s.log)
        if (!s.running) {
          if (timer) clearInterval(timer)
          running = false
          btn.textContent = '🚀 启动 AI 拓客'
          renderResult(s.result)
        }
      }, 3000)
    }

    document.getElementById('start-btn')!.addEventListener('click', async () => {
      const goal = (document.getElementById('goal') as HTMLTextAreaElement).value.trim()
      if (!goal) return toast('请描述你的拓客目标', 'warning')
      const d = await post<{ ok: boolean; msg: string }>('/smart-search', { goal })
      if (!d.ok) return toast(d.msg, 'warning')
      startPoll()
    })
    document.getElementById('fixed-btn')!.addEventListener('click', async () => {
      const industry = encodeURIComponent((document.getElementById('q-ind') as HTMLSelectElement).value)
      const province = encodeURIComponent((document.getElementById('q-prov') as HTMLInputElement).value)
      const d = await post(`/tasks/搜索发现/run`, undefined, { industry, province })
      if (!d.ok) return toast(d.msg, 'warning')
      toast('已按参数启动搜索发现（深挖校验自动串联），可到「采集任务」看进度')
    })
    document.getElementById('dig-btn')!.addEventListener('click', async () => {
      const name = (document.getElementById('dig-name') as HTMLInputElement).value.trim()
      if (!name) return toast('请输入公司名', 'warning')
      const btn = document.getElementById('dig-btn') as HTMLButtonElement
      const box = document.getElementById('dig-result')!
      btn.disabled = true; btn.textContent = '深挖中…'
      box.innerHTML = ''
      try {
        const r = await get<EnrichResult>('/enrich', { company: name }, 120000)
        const emails = r.emails || []
        const phones = r.phones || []
        box.innerHTML = `
          <table class="desc" style="margin-top:14px">
            <tr><td>官网</td><td>${esc(r.website || '未识别')}</td></tr>
            <tr><td>企业邮箱</td><td>${emails.length ? esc(emails.join(' / ')) : '公开源未找到'}</td></tr>
            <tr><td>电话（座机/400）</td><td>${phones.length ? esc(phones.join(' / ')) : '—'}</td></tr>
            <tr><td>地址</td><td>${esc(r.address || '—')}</td></tr>
            ${emails.length && r.email_sources ? `<tr><td>邮箱证据</td><td>${emails.map(e => {
              const ev = r.email_sources![e]
              return ev ? `<div class="dim">📎 <a href="${esc(ev.url)}" target="_blank">${esc(ev.url.slice(0, 46))}</a><br />「${esc(ev.snippet || '')}」</div>` : ''
            }).join('')}</td></tr>` : ''}
            <tr><td>信息来源</td><td>${(r.source_urls || []).slice(0, 4).map(u => `<a href="${esc(u)}" target="_blank" style="margin-right:10px;font-size:12px">${esc(u.slice(0, 50))}</a>`).join('')}</td></tr>
          </table>
          <div class="dim" style="margin-top:8px">${esc(r.msg || '')} · 个人手机号按合规规则自动剔除</div>`
      } catch (e: any) {
        box.innerHTML = `<div class="alert error" style="margin-top:14px">${esc(e.message || '深挖异常')}</div>`
        toast(e.message || '深挖超时或异常', 'error')
      } finally {
        btn.disabled = false; btn.textContent = '深挖'
      }
    })
    document.getElementById('dig-name')!.addEventListener('keyup', e => {
      if (e.key === 'Enter') (document.getElementById('dig-btn') as HTMLButtonElement).click()
    })

    // 恢复进行中的任务状态
    try {
      const s = await get<SmartStatus>('/smart-search/status')
      renderLogs(s.log)
      if (s.running) startPoll()
      else if (s.result) renderResult(s.result)
    } catch {}

    return () => { if (timer) clearInterval(timer) }
  },
}
