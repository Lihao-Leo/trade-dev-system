/** History 路由 + 应用骨架（侧边栏/顶栏/内容区） */
import { get } from './api'
import { esc, el, toast } from './ui'

export interface View {
  title: string
  render(root: HTMLElement): Promise<void | (() => void)>
}

const MENU = [
  { path: '/', label: '📊 数据驾驶舱' },
  { path: '/search', label: '🔍 智能拓客' },
  { path: '/lanes', label: '🚢 航线狙击' },
  { path: '/leads', label: '👥 客户线索池' },
  { path: '/copies', label: '✍️ 营销文案' },
  { path: '/tasks', label: '🕷️ 采集任务' },
  { path: '/channels', label: '🛠️ 渠道与合规' },
  { path: '/prompt', label: '🎯 触达策略库' },
  { path: '/sends', label: '📧 发送记录' },
  { path: '/inbox', label: '📬 回信工作台', badge: true },
  { path: '/settings', label: '🔑 API配置' },
]

let cleanup: (() => void) | void = null
let badgeTimer: ReturnType<typeof setInterval> | null = null

export function navigate(path: string): void {
  history.pushState({}, '', path)
  renderRoute()
}

export async function renderRoute(): Promise<void> {
  const root = document.getElementById('app')!
  if (cleanup) { try { cleanup() } catch {} cleanup = null }
  const path = location.pathname || '/'
  const mod = ROUTES[path] || ROUTES['/']
  const isPublic = (mod as any).public === true
  const token = localStorage.getItem('token')
  if (!isPublic && !token) { navigate('/login'); return }
  if (path === '/login' && token) { navigate('/'); return }

  if (isPublic) {
    root.innerHTML = ''
    cleanup = (await mod.render(root)) || null
    return
  }
  // 应用骨架
  root.innerHTML = `
    <div class="app">
      <aside class="side">
        <div class="logo">🌍 润衡·外贸客户开发系统</div>
        <nav class="menu">${MENU.map(m =>
          `<a href="${m.path}" data-link ${m.path === path ? 'class="active"' : ''}>${m.label}${m.badge ? '<span class="mbadge" id="inbox-badge" style="display:none"></span>' : ''}</a>`
        ).join('')}</nav>
        <div class="side-foot">v2.0 · 上海润衡国际物流</div>
      </aside>
      <div class="main-wrap">
        <header class="topbar">
          <span class="crumb">${esc(mod.title)}</span>
          <div class="top-right">
            <span>${esc(localStorage.getItem('username') || '')}</span>
            <a href="javascript:void(0)" id="logout" style="color:#909399">退出</a>
            <span class="tag dark-green">系统运行中</span>
            <span class="avatar">润</span>
          </div>
        </header>
        <main class="main" id="view"></main>
      </div>
    </div>`
  const view = document.getElementById('view')!
  cleanup = (await mod.render(view)) || null
  root.querySelector('#logout')!.addEventListener('click', () => {
    localStorage.removeItem('token'); localStorage.removeItem('username')
    navigate('/login')
  })
  loadBadge()
  if (badgeTimer) clearInterval(badgeTimer)
  badgeTimer = setInterval(loadBadge, 60000)
}

async function loadBadge(): Promise<void> {
  const b = document.getElementById('inbox-badge')
  if (!b) return
  try {
    const d = await get<{ total: number }>('/inbox', { status: 'pending', page: 1, size: 1 })
    b.textContent = String(d.total || '')
    b.style.display = d.total ? '' : 'none'
  } catch { /* 静默 */ }
}

export function startRouter(): void {
  document.addEventListener('click', e => {
    const a = (e.target as HTMLElement).closest('a[data-link]') as HTMLAnchorElement | null
    if (a) { e.preventDefault(); navigate(a.getAttribute('href')!) }
  })
  window.addEventListener('popstate', () => renderRoute())
  renderRoute()
}

/** 路由表（由 main.ts 注入） */
export const ROUTES: Record<string, View> = {}
