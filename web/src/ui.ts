/** UI 工具：转义 / 建元素 / Toast / 确认框 / 格式化 */
export function esc(s: any): string {
  return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] as string))
}

export function el(html: string): HTMLElement {
  const t = document.createElement('template')
  t.innerHTML = html.trim()
  return t.content.firstElementChild as HTMLElement
}

/** 顶部 Toast */
export function toast(msg: string, type: 'success' | 'error' | 'warning' | 'info' = 'success'): void {
  let box = document.querySelector('.toasts') as HTMLElement
  if (!box) {
    box = el('<div class="toasts"></div>')
    document.body.appendChild(box)
  }
  const t = el(`<div class="toast ${type}">${esc(msg)}</div>`)
  box.appendChild(t)
  setTimeout(() => { t.style.opacity = '0'; t.style.transition = 'opacity .3s'; setTimeout(() => t.remove(), 320) }, 3000)
}

/** 确认弹窗，resolve(true/false) */
export function confirmBox(title: string, msg = ''): Promise<boolean> {
  return new Promise(resolve => {
    const ov = el(`<div class="overlay"><div class="dlg" style="width:440px">
      <h3>${esc(title)}</h3>
      ${msg ? `<div class="dim" style="font-size:13px;line-height:1.7">${esc(msg)}</div>` : ''}
      <div class="dlg-foot">
        <button class="btn" data-act="no">取消</button>
        <button class="btn primary" data-act="yes">确定</button>
      </div>
    </div></div>`)
    document.body.appendChild(ov)
    const done = (v: boolean) => { ov.remove(); resolve(v) }
    ov.addEventListener('click', e => {
      const t = e.target as HTMLElement
      if (t.dataset.act === 'yes') done(true)
      else if (t.dataset.act === 'no' || t === ov) done(false)
    })
  })
}

/** 居中表单弹窗：content(el) 已含 .dlg-foot；返回关闭函数 */
export function modal(title: string, content: HTMLElement, width = 540): HTMLElement {
  const ov = el(`<div class="overlay"><div class="dlg" style="width:${width}px"></div></div>`)
  const dlg = ov.querySelector('.dlg') as HTMLElement
  const h = el(`<h3>${esc(title)}</h3>`)
  dlg.appendChild(h)
  dlg.appendChild(content)
  document.body.appendChild(ov)
  ov.addEventListener('click', e => { if (e.target === ov) close() })
  function close() { ov.remove() }
  return { close } as unknown as HTMLElement
}

/** 打开可关闭的遮罩容器（用于对话框组装），返回 {box, close} */
export function openDlg(title: string, width = 540): { box: HTMLElement; close: () => void } {
  const ov = el(`<div class="overlay"><div class="dlg" style="width:${width}px"><h3>${esc(title)}</h3></div></div>`)
  const dlg = ov.querySelector('.dlg') as HTMLElement
  document.body.appendChild(ov)
  ov.addEventListener('click', e => { if (e.target === ov) close() })
  function close() { ov.remove() }
  return { box: dlg, close }
}

export function fmtDT(s?: string): string {
  return (s || '').slice(5, 16).replace('T', ' ')
}
export function fmtDate(s?: string): string {
  return (s || '').slice(0, 10)
}

/** 进度条 */
export function progressBar(pct: number, red = false): string {
  return `<div class="progress"><i class="${red ? 'red' : ''}" style="width:${Math.min(Math.max(pct, 0), 100)}%"></i></div>`
}

/** 星级评分显示 */
export function stars(score: number): string {
  const n = Math.round(score / 20)
  return `<span style="color:#f7ba2a;font-size:12px">${'★'.repeat(n)}${'☆'.repeat(5 - n)}</span> <span class="dim">${score}</span>`
}

/** 右侧抽屉：返回内容容器与关闭函数 */
export function openDrawer(title: string): { body: HTMLElement; close: () => void } {
  const ov = el('<div class="drawer-overlay"></div>')
  const dr = el(`<div class="drawer"><div style="font-weight:700;font-size:15px;margin-bottom:14px">${esc(title)}</div><div class="drawer-body"></div></div>`)
  document.body.appendChild(ov)
  document.body.appendChild(dr)
  const close = () => { ov.remove(); dr.remove() }
  ov.addEventListener('click', close)
  return { body: dr.querySelector('.drawer-body') as HTMLElement, close }
}
