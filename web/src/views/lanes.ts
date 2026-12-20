/** 航线狙击：提单客户按航线聚合 × 货运全球网(GLA)询盘情报流
 * 打法：从左侧选一条航线 → 一键到线索池筛选该航线可触达客户；右侧询盘流同步最新需求信号
 */
import { get, post } from '../api'
import { esc, toast, openDlg } from '../ui'
import { navigate } from '../router'
import type { LaneSummaryResp, LaneSummary, LaneIntel, ListResp } from '../types'

let intelTimer: ReturnType<typeof setInterval> | null = null

export default {
  title: '航线狙击',
  async render(root: HTMLElement) {
    root.innerHTML = `
    <div class="row" style="gap:12px;margin-bottom:14px;align-items:stretch">
      <div class="card" style="flex:1;margin:0;display:flex;flex-direction:column;justify-content:center">
        <div class="dim" style="font-size:12px">提单客户航线</div>
        <div style="font-size:26px;font-weight:700" id="st-lanes">—</div>
      </div>
      <div class="card" style="flex:1;margin:0;display:flex;flex-direction:column;justify-content:center">
        <div class="dim" style="font-size:12px">询盘情报（货运全球网）</div>
        <div style="font-size:26px;font-weight:700" id="st-intel">—</div>
      </div>
      <div class="card" style="flex:1;margin:0;display:flex;flex-direction:column;justify-content:center">
        <div class="dim" style="font-size:12px">中国起运询盘（可直承）</div>
        <div style="font-size:26px;font-weight:700;color:var(--green)" id="st-cn">—</div>
      </div>
    </div>
    <div class="cols-7-5">
      <div class="card">
        <div class="card-h">📈 航线 × 客户分布（导入提单数据后自动聚合）</div>
        <div class="tbl-wrap"><table class="tbl" id="lane-tbl">
          <thead><tr><th style="min-width:170px">航线</th><th>线索</th><th>有邮箱</th><th>已合作</th>
            <th style="min-width:130px">主营商品</th><th>最近出运</th><th>操作</th></tr></thead>
          <tbody></tbody>
        </table></div>
        <div class="empty" id="lane-empty" style="display:none">
          还没有航线数据。到 <a href="/leads" data-link>客户线索池 → 导入CSV</a>，模板新增了「起运港/目的港/商品/箱量/最近出运」列，
          填上即可（国贸通/启航等提单数据平台的导出文件，把列名改成模板一致即可直接导入，同公司多票会自动合并成航线画像）
        </div>
      </div>
      <div class="card">
        <div class="card-h">📡 货运全球网 · 询盘情报流
          <span style="float:right">
            <button class="btn sm" id="bol-sync">📥 提单数据同步</button>
            <button class="btn primary sm" id="intel-sync">🔄 同步最新询盘</button>
          </span>
        </div>
        <div class="row" style="gap:8px;margin-bottom:10px">
          <input class="input" id="intel-q" placeholder="🔍 航线 / 港口 / 商品 / HS" style="flex:1;min-width:150px">
          <label class="dim" style="white-space:nowrap"><input type="checkbox" id="intel-cn" class="checkbox"> 仅中国起运</label>
          <button class="btn" id="intel-search">查</button>
        </div>
        <div id="intel-list" style="max-height:640px;overflow:auto;display:flex;flex-direction:column;gap:10px"></div>
        <div class="empty" id="intel-empty" style="display:none">暂无询盘情报，点右上「同步最新询盘」从货运全球网拉取</div>
        <div class="dim" id="intel-more" style="text-align:center;margin-top:10px"></div>
      </div>
    </div>`

    const q = <T extends HTMLElement = HTMLElement>(s: string) => root.querySelector(s) as T
    const intelFilter = { q: '', china: false, page: 1 }
    const PAGE = 15
    let intelTotal = 0

    async function loadSummary() {
      const d = await get<LaneSummaryResp>('/lanes/summary')
      q('#st-lanes').textContent = String(d.lanes_total || 0)
      q('#st-intel').textContent = String(d.intel_total || 0)
      q('#st-cn').textContent = String(d.intel_china || 0)
      const tbody = q('#lane-tbl tbody')
      tbody.innerHTML = (d.items || []).map((r: LaneSummary) => `<tr>
        <td><b>🚢 ${esc(r.lane)}</b></td>
        <td>${r.leads}</td>
        <td><span class="tag ${r.with_email ? 'green' : 'gray'}">${r.with_email}</span></td>
        <td>${r.partners || ''}</td>
        <td class="dim" style="font-size:12px">${esc(r.top_commodities || '—')}</td>
        <td class="dim" style="font-size:12px">${esc(r.last_ship_at || '—')}</td>
        <td><button class="btn link primary" data-snipe="${esc(r.lane)}">🎯 狙击此航线</button></td>
      </tr>`).join('')
      q('#lane-empty').style.display = (d.items || []).length ? 'none' : ''
      tbody.querySelectorAll('[data-snipe]').forEach(b => {
        b.addEventListener('click', () => {
          const lane = encodeURIComponent((b as HTMLElement).dataset.snipe!)
          navigate(`/leads?lane_q=${lane}`)
        })
      })
    }

    async function loadIntel(append = false) {
      const params: Record<string, any> = { page: intelFilter.page, size: PAGE }
      if (intelFilter.q) params.q = intelFilter.q
      if (intelFilter.china) params.china_only = 1
      const d = await get<ListResp<LaneIntel>>('/lanes/intel', params)
      intelTotal = d.total
      const box = q('#intel-list')
      const html = (d.items || []).map(it => intelCard(it)).join('')
      if (append) box.insertAdjacentHTML('beforeend', html)
      else box.innerHTML = html
      q('#intel-empty').style.display = (d.items || []).length ? 'none' : ''
      const shown = intelFilter.page * PAGE
      q('#intel-more').innerHTML = intelTotal > shown
        ? `<button class="btn sm" id="intel-load-more">加载更多（${intelTotal - shown} 条）</button>` : ''
      const more = q('#intel-load-more')
      if (more) more.addEventListener('click', () => { intelFilter.page++; loadIntel(true) })
      box.querySelectorAll('[data-iq]').forEach(b => {
        b.addEventListener('click', () => {
          const lane = encodeURIComponent((b as HTMLElement).dataset.iq!)
          navigate(`/leads?lane_q=${lane}`)
        })
      })
    }

    function intelCard(it: LaneIntel): string {
      const cn = it.is_china_origin
        ? '<span class="tag dark-green">🇨🇳 中国起运</span>'
        : '<span class="tag gray">海外段</span>'
      const meta = [it.mode, it.volume, it.hs_code ? `HS ${esc(it.hs_code)}` : ''].filter(Boolean).map(x => `<span class="tag dark">${esc(String(x))}</span>`).join(' ')
      return `<div class="tline-item ${cn ? 'success' : ''}" style="padding:10px">
        <div class="row" style="gap:6px;flex-wrap:wrap;margin-bottom:6px">
          <b>🚢 ${esc(it.lane)}</b> ${cn}${it.pol_port ? `<span class="dim" style="font-size:12px">（正文：${esc(it.pol_port)} → ${esc(it.pod_port)}）</span>` : ''}
        </div>
        <div class="row" style="gap:6px;flex-wrap:wrap;margin-bottom:6px">${meta}
          <span class="dim" style="font-size:12px;margin-left:auto">📅 ${esc(it.post_date || '—')}${it.valid_until ? ` · 有效期 ${esc(it.valid_until)}` : ''}</span></div>
        <div style="font-size:13px;color:#444;white-space:pre-wrap;max-height:120px;overflow:hidden">${esc(it.raw_text)}</div>
        <div class="row" style="gap:8px;margin-top:6px">
          ${it.commodity ? `<span class="dim" style="font-size:12px">📦 ${esc(it.commodity)}</span>` : ''}
          <button class="btn link sm primary" data-iq="${esc(it.lane)}" style="margin-left:auto">筛该航线客户</button>
        </div>
      </div>`
    }

    q('#intel-search').addEventListener('click', () => {
      intelFilter.q = q<HTMLInputElement>('#intel-q').value.trim()
      intelFilter.china = (q<HTMLInputElement>('#intel-cn') as HTMLInputElement).checked
      intelFilter.page = 1
      loadIntel()
    })
    q('#intel-q').addEventListener('keyup', e => { if (e.key === 'Enter') q('#intel-search').click() })
    q('#intel-cn').addEventListener('change', () => q('#intel-search').click())

    let syncing = false
    function watchTask(onDone: () => void) {
      if (intelTimer) clearInterval(intelTimer)
      intelTimer = setInterval(async () => {
        const t = await get<ListResp<{ status: string; msg: string }>>('/tasks', { page: 1, size: 1 })
        const cur = t.items[0]
        if (cur && cur.status !== 'running') {
          if (intelTimer) clearInterval(intelTimer)
          syncing = false
          onDone()
        }
      }, 5000)
    }

    q('#intel-sync').addEventListener('click', async () => {
      if (syncing) return
      const d = await post<{ ok: boolean; msg: string }>('/lanes/intel/sync', undefined, { max_pages: 1 })
      if (!d.ok) return toast(d.msg, 'warning')
      toast(d.msg)
      syncing = true
      const btn = q('#intel-sync') as HTMLButtonElement
      btn.disabled = true; btn.textContent = '同步中…'
      watchTask(() => {
        btn.disabled = false; btn.textContent = '🔄 同步最新询盘'
        loadSummary(); loadIntel()
      })
      setTimeout(async () => {   // 兜底：2分钟后恢复按钮
        if (syncing) { syncing = false; btn.disabled = false; btn.textContent = '🔄 同步最新询盘'; if (intelTimer) clearInterval(intelTimer) }
      }, 120000)
    })

    // ---------- 提单数据同步（billofladingdata US AMS） ----------
    q('#bol-sync').addEventListener('click', () => {
      const { box, close } = openDlg('📥 提单数据同步（美国海关 AMS 提单 → 出口商航线画像）', 560)
      box.insertAdjacentHTML('beforeend', `
        <div class="field"><label>HS 编码 *（6-8位，多个用逗号分隔）</label>
          <input class="input" id="b-hs" placeholder="如 940360（木家具）、852872（电视）、8429（挖掘机）" /></div>
        <div class="form-row">
          <div class="field" style="flex:1"><label>出运日期从（选填）</label><input class="input" id="b-from" type="date" /></div>
          <div class="field" style="flex:1"><label>到（选填）</label><input class="input" id="b-to" type="date" /></div>
        </div>
        <div class="field"><label>拉取条数（2 credits/条，注册送 1000）</label>
          <input class="input" id="b-max" type="number" value="20" min="5" max="100" /></div>
        <div class="alert info">每条提单解析出：中国出口商（客户）· 起运港→目的港（真实港口）· 商品/HS · 箱量重量 · 美国买家。同公司多票自动合并为航线画像，入库后到左侧航线表看分布</div>
        <div class="dlg-foot"><button class="btn" id="b-cancel">取消</button><button class="btn primary" id="b-ok">开始同步</button></div>`)
      box.querySelector('#b-cancel')!.addEventListener('click', close)
      box.querySelector('#b-ok')!.addEventListener('click', async () => {
        const hs = (box.querySelector('#b-hs') as HTMLInputElement).value.trim()
        if (!hs) return toast('请输入 HS 编码', 'warning')
        const body: Record<string, any> = {
          hs_codes: hs,
          max_records: Number((box.querySelector('#b-max') as HTMLInputElement).value) || 20,
        }
        const from = (box.querySelector('#b-from') as HTMLInputElement).value
        const to = (box.querySelector('#b-to') as HTMLInputElement).value
        if (from) body.date_from = from
        if (to) body.date_to = to
        const btn = box.querySelector('#b-ok') as HTMLButtonElement
        btn.disabled = true
        try {
          const d = await post<{ ok: boolean; msg: string }>('/lanes/bol/sync', body)
          if (!d.ok) { toast(d.msg, 'warning'); btn.disabled = false; return }
          close()
          toast(d.msg)
          syncing = true
          watchTask(() => { loadSummary(); loadIntel() })
        } catch (e: any) { toast(e.message || '请求失败', 'error'); btn.disabled = false }
      })
    })

    await loadSummary()
    await loadIntel()
    return () => { if (intelTimer) clearInterval(intelTimer) }
  },
}
