/** 登录落地页 */
import { toast } from '../ui'
import { navigate } from '../router'
import { get } from '../api'
import type { StatsResp } from '../types'

let submitted = false

export default {
  title: '登录',
  public: true,
  async render(root: HTMLElement) {
    root.innerHTML = `
    <div class="landing">
      <nav class="lnav">
        <div class="lg">🌍 润衡·外贸客户开发系统</div>
        <div><a class="navlink" href="#features">产品能力</a><a class="navlink" href="#workflow">工作流程</a><a class="navlink" href="#compliance">合规承诺</a></div>
      </nav>
      <section class="hero">
        <div>
          <div class="hero-badge">🤖 AI Agent 驱动 · 全流程自动化</div>
          <h1>让每一次出海触达<br />都从<span class="grad">有效邮箱</span>开始</h1>
          <p class="hero-sub">AI 搜索发现全球目标客户 → 官网核验 → 深挖企业邮箱 → SMTP 有效性校验 → 千人千面开发信。宁缺毋滥，只触达真实存在的人。</p>
          <div class="hero-stats">
            <div><b id="st-leads">—</b><span>在库客户线索</span></div>
            <div><b id="st-valid">—</b><span>有效可触达邮箱</span></div>
            <div><b id="st-channels">—</b><span>获客渠道在跑</span></div>
            <div><b>0元*</b><span>单条线索获取成本</span></div>
          </div>
        </div>
        <div class="login-card">
          <div class="l-title">登录工作台</div>
          <form id="login-form">
            <div class="field"><input class="input" id="username" placeholder="用户名" autocomplete="username" /></div>
            <div class="field"><input class="input" id="password" type="password" placeholder="密码" autocomplete="current-password" /></div>
            <button class="btn primary" style="width:100%;justify-content:center;padding:12px" id="login-btn" type="submit">登 录</button>
          </form>
          <div class="l-tip">遇到问题请联系系统管理员</div>
        </div>
      </section>
      <section id="features" class="lsection">
        <h2>四大核心能力</h2>
        <div class="lgrid4">
          <div class="feat"><div class="fi">🔍</div><b>AI 智能拓客</b><p>一句话描述目标客户画像，Agent 自动完成搜索、官网核验、邮箱挖掘、有效性校验全链路</p></div>
          <div class="feat"><div class="fi">🧠</div><b>千人千面开发信</b><p>基于客户行业/地区/历史触达自动生成个性化文案，内置合规四重检查与退订机制</p></div>
          <div class="feat"><div class="fi">📮</div><b>企业邮箱真实触达</b><p>支持腾讯企业邮/阿里云邮，批量发送随机间隔模拟人工，日上限保护发信域名信誉</p></div>
          <div class="feat"><div class="fi">🛡️</div><b>频率纪律 & 合规</b><p>抓取间隔/日上限代码级强制，连续失败自动熔断，个人手机号永不采集，退订即拉黑</p></div>
        </div>
      </section>
      <section id="workflow" class="lsection dark">
        <h2>一站式工作流程</h2>
        <div class="lflow">
          <div class="lstep"><i>1</i><b>发现</b><p>行业×地区矩阵搜索 + 展会名录</p></div>
          <div class="larr">→</div>
          <div class="lstep"><i>2</i><b>深挖</b><p>官网核验 · 联系页邮箱抽取 · 每个邮箱有来源</p></div>
          <div class="larr">→</div>
          <div class="lstep"><i>3</i><b>校验</b><p>SMTP握手确认邮箱真实存在</p></div>
          <div class="larr">→</div>
          <div class="lstep"><i>4</i><b>触达</b><p>千人千面文案 · 人工确认后发送 · 回信自动分类</p></div>
        </div>
      </section>
      <section id="compliance" class="lsection">
        <h2>我们的合规承诺</h2>
        <div class="lgrid3">
          <div class="c-item">🚫 不采集个人手机号，仅使用企业公开联系方式</div>
          <div class="c-item">📤 每封邮件含退订说明，退订自动加入抑制列表永不再触达</div>
          <div class="c-item">🐢 严格频率纪律：慢可以，封号不行</div>
        </div>
        <div class="lfoot">© 2026 上海润衡国际物流有限公司 · 外贸客户开发系统 v2.0 (Pure TypeScript)</div>
      </section>
    </div>`
    get<StatsResp>('/stats').then(d => {
      const total = Object.values(d.by_status || {}).reduce((a: number, b: any) => a + Number(b || 0), 0)
      ;(document.getElementById('st-leads') as HTMLElement).textContent = String(total)
      ;(document.getElementById('st-valid') as HTMLElement).textContent = String((d.by_status || {}).ready || 0)
      ;(document.getElementById('st-channels') as HTMLElement).textContent = String((d.today_channels || []).filter(c => c.state === 'running').length)
    }).catch(() => {})

    const form = document.getElementById('login-form') as HTMLFormElement
    form.addEventListener('submit', async e => {
      e.preventDefault()
      if (submitted) return
      const username = (document.getElementById('username') as HTMLInputElement).value.trim()
      const password = (document.getElementById('password') as HTMLInputElement).value
      if (!username || !password) return toast('请输入账号密码', 'warning')
      submitted = true
      const btn = document.getElementById('login-btn') as HTMLButtonElement
      btn.textContent = '登录中…'
      try {
        const res = await fetch('/api/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username, password }) })
        const data = await res.json()
        if (!res.ok) throw new Error(data.detail || '登录失败')
        localStorage.setItem('token', data.token)
        localStorage.setItem('username', data.username)
        navigate('/')
      } catch (err: any) {
        toast(err.message || '登录失败', 'error')
        btn.textContent = '登 录'
      } finally {
        submitted = false
      }
    })
  },
}
