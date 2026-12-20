/** API 配置页 */
import { get, post } from '../api'
import { esc, openDlg, toast } from '../ui'
import type { SettingsResp, ProviderCfg } from '../types'

let form = { provider: '', model: '', api_key: '' }
let providers: ProviderCfg[] = []
let serperOk = false
let serperMasked = ''
let bolOk = false
let bolMasked = ''

export default {
  title: 'API配置',
  async render(root: HTMLElement) {
    root.innerHTML = `
    <div class="card">
      <div class="card-h">🔑 模型与搜索 API 配置<span class="dim" style="font-weight:400;margin-left:10px">保存到 config/.env.json（权限600），采集/文案/深挖任务自动读取</span></div>
      <div style="max-width:680px">
        <div class="field">
          <label>AI 模型厂商（支持国内外主流厂商）</label>
          <select class="input" id="provider"></select>
        </div>
        <div class="field"><label>模型名（留空用默认）</label><input class="input" id="model" /></div>
        <div class="field"><label id="key-label">API Key</label><input class="input" id="api-key" type="password" /></div>
        <div class="row" style="margin-bottom:8px">
          <button class="btn primary" id="save-btn">💾 保存并测试连通</button>
          <button class="btn" id="test-btn">只测试（用已保存的Key发真实请求）</button>
        </div>
        <hr style="border:none;border-top:1px solid var(--line);margin:16px 0" />
        <div class="field">
          <label>Serper API Key（谷歌搜索，免费额度2500次）</label>
          <div id="serper-tag" style="margin-bottom:6px"></div>
          <input class="input" id="serper-key" type="password" placeholder="在 serper.dev 注册获取" />
          <button class="btn" id="serper-btn" style="margin-top:8px">保存 Serper Key</button>
        </div>
        <hr style="border:none;border-top:1px solid var(--line);margin:16px 0" />
        <div class="field">
          <label>提单数据 API Key（billofladingdata.com，美国海关 AMS 提单，注册送 1000 credits，2 credits/条）</label>
          <div id="bol-tag" style="margin-bottom:6px"></div>
          <input class="input" id="bol-key" type="password" placeholder="在 billofladingdata.com 注册开发者账号获取" />
          <button class="btn" id="bol-btn" style="margin-top:8px">保存提单数据 Key</button>
          <div class="dim" style="margin-top:6px">配置后到「航线狙击」页按 HS 编码同步真实出口商航线画像</div>
        </div>
      </div>
      <div id="alerts" style="margin-top:14px"></div>
    </div>`

    async function load() {
      const d = await get<SettingsResp>('/settings')
      providers = d.providers
      serperOk = d.serper_ok; serperMasked = d.serper_masked
      bolOk = !!d.bol_ok; bolMasked = d.bol_masked || ''
      if (!form.provider && d.active) form.provider = d.active
      else if (!form.provider && providers.length) form.provider = providers[0].id
      const cur = providers.find(p => p.id === form.provider)
      form.model = d.llm_model || cur?.model || ''
      renderForm()
    }

    function renderForm() {
      const sel = document.getElementById('provider') as HTMLSelectElement
      sel.innerHTML = providers.map(p => {
        const cur = p.id === form.provider
        return `<option value="${esc(p.id)}" ${cur ? 'selected' : ''}>${esc(p.name)}（默认模型 ${esc(p.model)}）${p.configured ? ' ✓已配置' : ''}</option>`
      }).join('')
      const cur = providers.find(p => p.id === form.provider)
      ;(document.getElementById('model') as HTMLInputElement).value = form.model
      const keyLabel = document.getElementById('key-label') as HTMLElement
      keyLabel.textContent = `API Key（${cur?.name || ''}）`
      const keyInput = document.getElementById('api-key') as HTMLInputElement
      keyInput.value = ''
      keyInput.placeholder = cur?.configured ? `${cur.masked}（已保存，输入新值可更换）` : '输入 Key'
      ;(document.getElementById('serper-tag') as HTMLElement).innerHTML =
        serperOk ? `<span class="tag green">已配置 ${esc(serperMasked)}</span>` : '<span class="tag gray">未配置</span>'
      ;(document.getElementById('bol-tag') as HTMLElement).innerHTML =
        bolOk ? `<span class="tag green">已配置 ${esc(bolMasked)}</span>` : '<span class="tag gray">未配置</span>'
      if (!providers.some(p => p.configured)) {
        showAlert('error', '⚠️ 未配置任何 LLM：AI 解析/官网判断/文案生成/邮箱抽取均已降级，仅保留搜索与规则能力')
      }
    }

    function showAlert(type: string, msg: string) {
      const box = document.getElementById('alerts')!
      box.innerHTML = `<div class="alert ${type}">${esc(msg)}</div>` + box.innerHTML
    }

    document.getElementById('provider')!.addEventListener('change', e => {
      form.provider = (e.target as HTMLSelectElement).value
      form.api_key = ''
      const cur = providers.find(p => p.id === form.provider)
      form.model = cur?.model || ''
      renderForm()
    })
    document.getElementById('save-btn')!.addEventListener('click', async () => {
      form.model = (document.getElementById('model') as HTMLInputElement).value
      form.api_key = (document.getElementById('api-key') as HTMLInputElement).value
      const d = await post<{ ok: boolean; msg?: string }>('/settings', { provider: form.provider, api_key: form.api_key, model: form.model })
      if (!d.ok) return toast(d.msg || '保存失败', 'warning')
      toast('已保存')
      await load()
      ping(true)
    })
    document.getElementById('test-btn')!.addEventListener('click', () => ping(false))
    async function ping(silent: boolean) {
      const d = await post<{ ok: boolean; msg: string }>('/llm/test', { provider: form.provider })
      showAlert(d.ok ? 'success' : 'error', d.msg)
      if (!silent) toast((d.ok ? '✅ ' : '❌ ') + d.msg, d.ok ? 'success' : 'error')
    }
    document.getElementById('serper-btn')!.addEventListener('click', async () => {
      const key = (document.getElementById('serper-key') as HTMLInputElement).value
      if (!key) return toast('请输入 Serper Key', 'warning')
      await post('/settings', { serper_key: key })
      ;(document.getElementById('serper-key') as HTMLInputElement).value = ''
      toast('Serper Key 已保存')
      load()
    })
    document.getElementById('bol-btn')!.addEventListener('click', async () => {
      const key = (document.getElementById('bol-key') as HTMLInputElement).value
      if (!key) return toast('请输入提单数据 API Key', 'warning')
      await post('/settings', { bol_key: key })
      ;(document.getElementById('bol-key') as HTMLInputElement).value = ''
      toast('提单数据 Key 已保存')
      load()
    })
    await load()
  },
}
