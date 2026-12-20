/** 数据驾驶舱：KPI + 图表 + 渠道状态 + 自动驾驶 */
import * as echarts from 'echarts'
import { get, post } from '../api'
import { esc, toast } from '../ui'
import type { StatsResp, SankeyResp, RadarResp, AutopilotResp } from '../types'

let apTimer: ReturnType<typeof setInterval> | null = null

export default {
  title: '工作台',
  async render(root: HTMLElement) {
    root.innerHTML = `
    <div class="grid4" id="kpis"></div>
    <div class="cols-7-5" style="margin-top:16px">
      <div class="card"><div class="card-h">📈 近30天线索新增趋势</div><div id="c-trend" style="height:300px"></div></div>
      <div class="card"><div class="card-h">🎯 线索转化漏斗</div><div id="c-funnel" style="height:300px"></div></div>
    </div>
    <div class="cols-7-5" style="margin-top:0">
      <div class="card"><div class="card-h">🌊 线索转化链路（桑基图 · 真实数据）</div><div id="c-sankey" style="height:300px"></div></div>
      <div class="card"><div class="card-h">🕸️ 渠道健康度雷达</div><div id="c-radar" style="height:300px"></div></div>
    </div>
    <div class="cols-8-4" style="margin-top:0">
      <div class="card"><div class="card-h">⚡ 今日渠道运行状态<span class="tag orange" style="margin-left:auto">频率纪律生效中</span></div>
        <div class="tbl-wrap"><table class="tbl" id="ch-tbl" style="--x:0"><tbody></tbody></table></div>
      </div>
      <div class="card"><div class="card-h">🍪 渠道线索占比</div><div id="c-pie" style="height:260px"></div></div>
    </div>
    <div class="card">
      <div class="card-h">🚗 每日自动驾驶（深挖 → 校验 → 生成文案草稿；发送始终人工确认）<span class="tag" id="ap-tag" style="margin-left:auto">○ 未开启</span></div>
      <div class="row">
        <label class="switch"><input type="checkbox" id="ap-enabled"><span class="knob"></span></label>
        <span>开启后每天 <input type="time" class="input" id="ap-time" style="width:110px" value="09:00"> 自动执行</span>
        <span>深挖 <input type="number" class="input" id="ap-enrich" style="width:80px" value="30"> 条</span>
        <span>校验 <input type="number" class="input" id="ap-verify" style="width:80px" value="30"> 条</span>
        <span>文案 <input type="number" class="input" id="ap-copy" style="width:80px" value="30"> 条</span>
        <span>收件箱每 <input type="number" class="input" id="ap-imap" style="width:70px" value="10"> 分钟扫描</span>
        <button class="btn primary" id="ap-run">▶ 立即跑一次</button>
      </div>
      <div class="dim" style="margin-top:12px" id="ap-foot">上次运行：从未</div>
    </div>`

    const dboard = await get<{ sources: { source: string; count: number }[] }>('/dashboard')
    const stats = await get<StatsResp>('/stats')
    const charts: echarts.ECharts[] = []

    // ---- KPI ----
    const b = stats.by_status || {}
    const k = stats.kpi
    const leadsTotal = (b.new || 0) + (b.copying || 0) + (b.ready || 0)
    const kpis = [
      { label: '线索池总量', value: leadsTotal, icon: '👥', glow: 'rgba(47,84,235,.08)', color: '#2f54eb', up: k?.up_7d ?? 0, sub: `7日新增 ${k?.new_7d ?? 0} 条` },
      { label: '今日新增', value: k?.today_new ?? stats.trend?.at(-1)?.count ?? 0, icon: '📈', glow: 'rgba(19,194,194,.08)', color: '#13c2c2', up: 0, sub: `邮箱有效率 ${stats.email_valid_rate ?? 0}%` },
      { label: '文案待确认', value: b.copying || 0, icon: '✍️', glow: 'rgba(250,173,20,.08)', color: '#faad14', up: 0, sub: '确认后进入可发信队列' },
      { label: '可发信客户', value: b.ready || 0, icon: '📮', glow: 'rgba(82,196,26,.08)', color: '#52c41a', up: 0, sub: leadsTotal ? `占线索池 ${Math.round((b.ready || 0) * 100 / leadsTotal)}%` : '—' },
    ]
    ;(root.querySelector('#kpis') as HTMLElement).innerHTML = kpis.map(c => `
      <div class="card kpi" style="--glow:${c.glow}">
        <div class="kpi-top"><div><div class="kpi-label">${c.label}</div><div class="kpi-val" style="color:${c.color}">${c.value}</div></div>
        <div class="kpi-ico" style="background:${c.glow}">${c.icon}</div></div>
        <div class="kpi-foot">${c.up !== 0 ? `<span class="trend" style="background:${c.up > 0 ? '#fff1f0' : '#f6ffed'};color:${c.up > 0 ? '#f5222d' : '#52c41a'}">${c.up > 0 ? '▲' : '▼'} ${Math.abs(c.up)}%</span><span class="dim">较上周</span>` : ''}<span class="dim" style="margin-left:auto">${esc(c.sub)}</span></div>
      </div>`).join('')

    // ---- 图表 ----
    const trend = echarts.init(root.querySelector('#c-trend') as HTMLElement)
    trend.setOption({
      tooltip: { trigger: 'axis' },
      grid: { left: 40, right: 20, top: 20, bottom: 30 },
      xAxis: { type: 'category', data: (stats.trend || []).map(t => t.date), axisLabel: { interval: 4 } },
      yAxis: { type: 'value' },
      series: [{ data: (stats.trend || []).map(t => t.count), type: 'line', smooth: true, areaStyle: { opacity: 0.15 }, itemStyle: { color: '#2f54eb' }, symbolSize: 5 }],
    })
    const funnel = echarts.init(root.querySelector('#c-funnel') as HTMLElement)
    funnel.setOption({
      tooltip: {},
      series: [{ type: 'funnel', left: '10%', width: '80%', label: { formatter: '{b}: {c}' },
        data: [
          { value: (b.new || 0) + (b.copying || 0) + (b.ready || 0), name: '采集入库' },
          { value: (b.copying || 0) + (b.ready || 0), name: '校验通过' },
          { value: (b.copying || 0) + (b.ready || 0), name: '文案生成' },
          { value: b.ready || 0, name: '文案确认(可发信)' },
        ] }],
    })
    const pie = echarts.init(root.querySelector('#c-pie') as HTMLElement)
    pie.setOption({
      tooltip: {}, legend: { bottom: 0 },
      series: [{ type: 'pie', radius: ['40%', '65%'], center: ['50%', '45%'], label: { formatter: '{b}\n{d}%' },
        data: (dboard.sources || []).map(x => ({ name: x.source, value: x.count })) }],
    })
    charts.push(trend, funnel, pie)
    get<SankeyResp>('/funnel-sankey').then(sk => {
      const sankey = echarts.init(root.querySelector('#c-sankey') as HTMLElement)
      sankey.setOption({
        tooltip: { trigger: 'item' },
        series: [{ type: 'sankey', left: 10, right: 90, top: 10, bottom: 10, nodeWidth: 14, nodeGap: 14, focus: 'adjacency',
          itemStyle: { borderRadius: 6, color: '#2f54eb' }, lineStyle: { color: 'gradient', curveness: 0.5, opacity: 0.35 },
          label: { fontSize: 12 }, data: sk.nodes, links: sk.links }],
      })
      charts.push(sankey)
    })
    get<RadarResp>('/channel-radar').then(rd => {
      const radar = echarts.init(root.querySelector('#c-radar') as HTMLElement)
      const palette = ['#2f54eb', '#13c2c2', '#faad14', '#52c41a', '#722ed1']
      radar.setOption({
        tooltip: {}, legend: { bottom: 0, textStyle: { fontSize: 11 } },
        radar: { indicator: rd.indicators, radius: '62%', center: ['50%', '46%'],
          axisName: { color: '#6b7688', fontSize: 11 }, splitArea: { areaStyle: { color: ['#f7f9fd', '#fff'] } } },
        series: [{ type: 'radar', areaStyle: { opacity: 0.15 },
          data: rd.series.map((s, i) => ({ name: s.name, value: s.value, itemStyle: { color: palette[i % 5] } })) }],
      })
      charts.push(radar)
    })

    // ---- 渠道状态 ----
    const STATE: Record<string, string> = { running: '采集中', breaker: '已熔断', idle: '待调度' }
    ;(root.querySelector('#ch-tbl tbody') as HTMLElement).innerHTML = (stats.today_channels || []).map(c => {
      const pct = Math.min(Math.round((c.count || 0) * 100 / (c.cap || 100)), 100)
      return `<tr><td style="width:110px"><span class="dot st-${c.state}"></span>${esc(c.name)}</td>
        <td><div class="progress"><i class="${c.state === 'breaker' ? 'red' : ''}" style="width:${pct}%"></i></div></td>
        <td style="width:150px" class="dim">${c.count}/${c.cap} 条 · ${STATE[c.state] || c.state}</td></tr>`
    }).join('')

    // ---- 自动驾驶 ----
    async function loadAp() {
      const d = await get<AutopilotResp>('/autopilot')
      const c = d.cfg
      ;(root.querySelector('#ap-enabled') as HTMLInputElement).checked = !!c.AP_ENABLED
      ;(root.querySelector('#ap-time') as HTMLInputElement).value = c.AP_TIME || '09:00'
      ;(root.querySelector('#ap-enrich') as HTMLInputElement).value = String(c.AP_ENRICH_LIMIT)
      ;(root.querySelector('#ap-verify') as HTMLInputElement).value = String(c.AP_VERIFY_LIMIT)
      ;(root.querySelector('#ap-copy') as HTMLInputElement).value = String(c.AP_COPY_LIMIT)
      ;(root.querySelector('#ap-imap') as HTMLInputElement).value = String(Math.round(c.IMAP_SCAN_INTERVAL / 60))
      ;(root.querySelector('#ap-tag') as HTMLElement).textContent = c.AP_ENABLED ? '● 运行中' : '○ 未开启'
      ;(root.querySelector('#ap-tag') as HTMLElement).className = `tag ${c.AP_ENABLED ? 'dark-green' : 'gray'}`
      ;(root.querySelector('#ap-foot') as HTMLElement).textContent =
        `上次运行：${d.last_run || '从未运行'}${d.worker?.msg ? ' · ' + d.worker.msg : ''}`
    }
    async function saveAp() {
      await post('/autopilot', {
        AP_ENABLED: (root.querySelector('#ap-enabled') as HTMLInputElement).checked,
        AP_TIME: (root.querySelector('#ap-time') as HTMLInputElement).value || '09:00',
        AP_ENRICH_LIMIT: Number((root.querySelector('#ap-enrich') as HTMLInputElement).value) || 30,
        AP_VERIFY_LIMIT: Number((root.querySelector('#ap-verify') as HTMLInputElement).value) || 30,
        AP_COPY_LIMIT: Number((root.querySelector('#ap-copy') as HTMLInputElement).value) || 30,
        IMAP_SCAN_INTERVAL: (Number((root.querySelector('#ap-imap') as HTMLInputElement).value) || 10) * 60,
      })
      toast('自动驾驶配置已保存')
      loadAp()
    }
    root.querySelector('#ap-enabled')!.addEventListener('change', saveAp)
    ;['ap-time', 'ap-enrich', 'ap-verify', 'ap-copy', 'ap-imap'].forEach(id => {
      root.querySelector('#' + id)!.addEventListener('change', saveAp)
    })
    root.querySelector('#ap-run')!.addEventListener('click', async e => {
      const btn = e.target as HTMLButtonElement
      const r = await post<{ ok: boolean; msg: string }>('/autopilot/run-once')
      if (!r.ok) return toast(r.msg, 'warning')
      btn.disabled = true
      toast(r.msg)
      if (apTimer) clearInterval(apTimer)
      apTimer = setInterval(async () => {
        const d = await get<AutopilotResp>('/autopilot')
        ;(root.querySelector('#ap-foot') as HTMLElement).textContent = `上次运行：${d.last_run || '—'}${d.worker?.msg ? ' · ' + d.worker.msg : ''}`
        if (!d.worker?.running) {
          if (apTimer) clearInterval(apTimer)
          btn.disabled = false
          toast('流水线执行完成：' + (d.worker?.msg || ''))
        }
      }, 8000)
    })
    loadAp()

    const onResize = () => charts.forEach(c => c.resize())
    window.addEventListener('resize', onResize)
    return () => { window.removeEventListener('resize', onResize); charts.forEach(c => c.dispose()); if (apTimer) clearInterval(apTimer) }
  },
}
