/** 渠道与合规页 */
import { get, post } from '../api'
import { esc, openDlg, toast } from '../ui'
import type { ChannelCfg, AuthStatus, ListResp } from '../types'

const NEED_LOGIN = ['探迹', '跨境魔方', '货运全球网']
const FETCHER: Record<string, string> = { http: 'HTTP直连', playwright: 'Playwright', api: 'API直调' }
const PARSER: Record<string, string> = { rules: '规则', hybrid: '规则+LLM兜底', api: 'API' }
let auth: Record<string, AuthStatus> = {}

export default {
  title: '渠道与合规',
  async render(root: HTMLElement) {
    root.innerHTML = `
    <div class="card">
      <div class="alert info">零密码模式：需要登录的渠道点击「去授权」弹出真实浏览器，手动登录后系统只保存 cookie 会话（不保存密码），之后采集自动携带登录态</div>
      <div class="tbl-wrap"><table class="tbl" id="tbl">
        <thead><tr><th>渠道</th><th>抓取方式</th><th>解析模式</th><th>授权状态</th><th>抓取间隔</th><th>日上限</th><th style="min-width:150px">今日进度</th><th>熔断</th><th>操作</th></tr></thead>
        <tbody></tbody>
      </table></div>
    </div>`

    async function load() {
      const d = await get<ListResp<ChannelCfg>>('/channels')
      const need = d.items.filter(r => NEED_LOGIN.includes(r.name))
      await Promise.all(need.map(async r => { auth[r.name] = await get<AuthStatus>(`/channels/${r.name}/auth-status`) }))
      const tbody = root.querySelector('tbody')!
      tbody.innerHTML = d.items.map(r => {
        const nl = NEED_LOGIN.includes(r.name)
        const a = auth[r.name]
        let authCell: string
        if (!nl) authCell = '<span class="tag gray">无需授权</span>'
        else if (a?.authorized) authCell = `<span class="tag ${a.healthy ? 'dark-green' : 'dark-red'}">${a.healthy ? '已授权' : '疑似过期'}</span><div class="dim">保存于 ${esc(a.saved_at || '')}（${a.age_hours ?? '—'}h 前）</div>`
        else authCell = '<span class="tag orange">未授权 · 无法采集</span>'
        const pct = Math.min(Math.round((r.today_count || 0) * 100 / (r.daily_cap || 100)), 100)
        return `<tr>
          <td><b>${esc(r.name)}</b><div class="dim">${nl ? '🔒 需登录' : '🌐 无需登录'}</div></td>
          <td><span class="tag gray">${FETCHER[r.fetcher] || esc(r.fetcher)}</span></td>
          <td><span class="tag ${r.parser === 'rules' ? 'green' : r.parser === 'hybrid' ? 'orange' : 'blue'}">${PARSER[r.parser] || esc(r.parser)}</span></td>
          <td>${authCell}</td>
          <td>${r.interval ? r.interval + 's' : '—'}</td>
          <td>${r.daily_cap}</td>
          <td><div class="progress"><i class="${r.breaker ? 'red' : ''}" style="width:${pct}%"></i></div><div class="dim">${r.today_count}/${r.daily_cap} 条</div></td>
          <td>${r.breaker ? '<span class="tag dark-red">已熔断</span>' : '<span class="tag green">正常</span>'}</td>
          <td style="white-space:nowrap">
            <label class="switch" style="margin-right:8px"><input type="checkbox" data-toggle="${esc(r.name)}" ${r.enabled ? 'checked' : ''}><span class="knob"></span></label>
            ${nl ? `<button class="btn link" data-auth="${esc(r.name)}">去授权</button>` : ''}
            ${r.breaker ? `<button class="btn link warning" data-reset="${esc(r.name)}">重置熔断</button>` : ''}
          </td>
        </tr>`
      }).join('')
      bind()
    }

    function bind() {
      root.querySelectorAll('[data-toggle]').forEach(el => {
        el.addEventListener('change', async e => {
          const name = (e.target as HTMLElement).dataset.toggle!
          const d = await post(`/channels/${name}/toggle`)
          toast(`${name} 已${(d as any).enabled ? '启用' : '停用'}`)
        })
      })
      root.querySelectorAll('[data-reset]').forEach(b => {
        b.addEventListener('click', async e => {
          await post(`/channels/${(e.target as HTMLElement).dataset.reset!}/reset-breaker`)
          toast('熔断已重置')
          load()
        })
      })
      root.querySelectorAll('[data-auth]').forEach(b => {
        b.addEventListener('click', e => authDlg((e.target as HTMLElement).dataset.auth!))
      })
    }

    function authDlg(name: string) {
      const { box, close } = openDlg(`🔑 ${name} 授权登录`, 560)
      box.insertAdjacentHTML('beforeend', `
        <div class="row" style="gap:8px;margin-bottom:14px">
          <span class="tag dark">① 弹出浏览器</span><span class="t3">→</span>
          <span class="tag orange">② 手动登录</span><span class="dim">→</span>
          <span class="tag green">③ 自动保存会话（仅 cookie，不存密码）</span>
        </div>
        <div class="alert success">授权后：采集任务自动携带该登录态执行；会话一般可维持数天，过期后任务自动暂停并提醒重新授权</div>
        <div class="row" style="justify-content:flex-end">
          <button class="btn" id="auth-close">关闭</button>
          <button class="btn primary" id="auth-go">打开浏览器并登录</button>
        </div>`)
      ;(box.querySelector('#auth-close') as HTMLElement).onclick = close
      ;(box.querySelector('#auth-go') as HTMLElement).onclick = async () => {
        await post(`/channels/${name}/authorize`)
        toast('浏览器已弹出，请在窗口中完成登录；系统检测到成功后自动保存会话')
        setTimeout(() => { close(); load() }, 6000)
      }
    }

    await load()
  },
}
