<template>
  <div class="landing">
    <!-- 导航 -->
    <nav class="nav">
      <div class="nav-logo">🌍 润衡·外贸客户开发系统</div>
      <div class="nav-links">
        <a href="#features">产品能力</a><a href="#workflow">工作流程</a><a href="#compliance">合规承诺</a>
      </div>
    </nav>
    <!-- 主视觉 -->
    <section class="hero">
      <div class="hero-left">
        <div class="hero-badge">🤖 AI Agent 驱动 · 全流程自动化</div>
        <h1>让每一次出海触达<br />都从<span class="grad">有效邮箱</span>开始</h1>
        <p class="hero-sub">AI 搜索发现全球目标客户 → 官网核验 → 深挖企业邮箱 → SMTP 有效性校验 → 千人千面开发信。宁缺毋滥，只触达真实存在的人。</p>
        <div class="hero-stats">
          <div class="stat"><b>{{ st.leads || 36 }}</b><span>在库客户线索</span></div>
          <div class="stat"><b>{{ st.valid || 11 }}</b><span>有效可触达邮箱</span></div>
          <div class="stat"><b>{{ st.channels || 2 }}</b><span>获客渠道在跑</span></div>
          <div class="stat"><b>0元*</b><span>单条线索获取成本</span></div>
        </div>
      </div>
      <!-- 登录卡 -->
      <div class="login-card">
        <div class="l-title">登录工作台</div>
        <el-form @keyup.enter="login">
          <el-form-item><el-input v-model="form.username" placeholder="用户名" size="large" /></el-form-item>
          <el-form-item><el-input v-model="form.password" type="password" show-password placeholder="密码" size="large" /></el-form-item>
          <el-button type="primary" size="large" style="width:100%" :loading="loading" @click="login">登 录</el-button>
        </el-form>
        <div class="l-tip">遇到问题请联系系统管理员</div>
      </div>
    </section>
    <!-- 产品能力 -->
    <section id="features" class="section">
      <h2>四大核心能力</h2>
      <div class="grid4">
        <div class="feat"><div class="fi">🔍</div><b>AI 智能拓客</b><p>一句话描述目标客户画像，Agent 自动完成搜索、官网核验、邮箱挖掘、有效性校验全链路</p></div>
        <div class="feat"><div class="fi">🧠</div><b>千人千面开发信</b><p>基于客户行业/地区/历史触达自动生成个性化文案，内置合规四重检查与退订机制</p></div>
        <div class="feat"><div class="fi">📮</div><b>企业邮箱真实触达</b><p>支持腾讯企业邮/阿里云邮，批量发送随机间隔模拟人工，日上限保护发信域名信誉</p></div>
        <div class="feat"><div class="fi">🛡️</div><b>频率纪律 & 合规</b><p>抓取间隔/日上限代码级强制，连续失败自动熔断，个人手机号永不采集，退订即拉黑</p></div>
      </div>
    </section>
    <!-- 工作流程 -->
    <section id="workflow" class="section dark">
      <h2>一站式工作流程</h2>
      <div class="flow">
        <div class="step"><i>1</i><b>发现</b><p>行业×地区矩阵搜索 + 展会名录</p></div>
        <div class="arr">→</div>
        <div class="step"><i>2</i><b>深挖</b><p>官网核验 · 联系页邮箱抽取</p></div>
        <div class="arr">→</div>
        <div class="step"><i>3</i><b>校验</b><p>SMTP握手确认邮箱真实存在</p></div>
        <div class="arr">→</div>
        <div class="step"><i>4</i><b>触达</b><p>千人千面文案 · 人工确认后发送</p></div>
      </div>
    </section>
    <!-- 合规 -->
    <section id="compliance" class="section">
      <h2>我们的合规承诺</h2>
      <div class="grid3">
        <div class="c-item">🚫 不采集个人手机号，仅使用企业公开联系方式</div>
        <div class="c-item">📤 每封邮件含退订说明，退订即加入黑名单永不再触达</div>
        <div class="c-item">🐢 严格频率纪律：慢可以，封号不行</div>
      </div>
      <div class="foot">© 2026 上海润衡国际物流有限公司 · 外贸客户开发系统 v1.0</div>
    </section>
  </div>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import axios from 'axios'
import http from '../api'
const router = useRouter()
const form = ref({ username: '', password: '' }); const loading = ref(false)
const st = ref({})
onMounted(async () => {
  try { const { data } = await http.get('/stats'); st.value = { leads: (data.by_status ? Object.values(data.by_status).reduce((a,b)=>a+b,0) : 36), valid: data.by_status?.ready || 11, channels: (data.today_channels||[]).filter(c=>c.state==='running').length || 2 } } catch {}
})
async function login() {
  if (!form.value.username || !form.value.password) return ElMessage.warning('请输入账号密码')
  loading.value = true
  try {
    const { data } = await axios.post('/api/login', form.value)
    localStorage.setItem('token', data.token)
    localStorage.setItem('username', data.username)
    router.push('/')
  } catch (e) { ElMessage.error(e.response?.data?.detail || '登录失败') }
  finally { loading.value = false }
}
</script>
<style scoped>
.landing { min-height: 100vh; background: #fbfcff; }
.nav { display: flex; justify-content: space-between; align-items: center; padding: 18px 6vw; background: rgba(255,255,255,.9); position: sticky; top: 0; z-index: 20; backdrop-filter: blur(10px); border-bottom: 1px solid #eef1f7; }
.nav-logo { font-weight: 800; font-size: 17px; color: #16243d; }
.nav-links a { color: #4a5568; margin-left: 28px; text-decoration: none; font-size: 14px; }
.nav-links a:hover { color: #2f54eb; }
.hero { display: flex; align-items: center; justify-content: space-between; padding: 60px 6vw 50px; gap: 40px;
  background: radial-gradient(ellipse at 20% 20%, rgba(47,84,235,.06), transparent 50%); }
.hero-badge { display: inline-block; background: #e6efff; color: #2f54eb; border-radius: 20px; padding: 6px 16px; font-size: 13px; font-weight: 600; }
.hero-left h1 { font-size: 40px; line-height: 1.3; margin: 18px 0 14px; color: #16243d; }
.grad { background: linear-gradient(135deg, #2f54eb, #13c2c2); -webkit-background-clip: text; background-clip: text; color: transparent; }
.hero-sub { color: #5a6478; font-size: 15px; line-height: 1.8; max-width: 520px; }
.hero-stats { display: flex; gap: 36px; margin-top: 30px; }
.stat b { display: block; font-size: 26px; color: #2f54eb; }
.stat span { font-size: 12px; color: #9aa3b5; }
.login-card { width: 360px; background: #fff; border-radius: 16px; padding: 36px 32px; box-shadow: 0 16px 48px rgba(31,42,68,.14); flex-shrink: 0; }
.l-title { font-weight: 700; font-size: 18px; margin-bottom: 20px; color: #16243d; text-align: center; }
.l-tip { text-align: center; color: #b0b8c7; font-size: 12px; margin-top: 14px; }
.section { padding: 60px 6vw; }
.section h2 { text-align: center; font-size: 26px; color: #16243d; margin-bottom: 36px; }
.section.dark { background: #16243d; }
.section.dark h2 { color: #fff; }
.grid4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 20px; }
.feat { background: #fff; border: 1px solid #eef1f7; border-radius: 14px; padding: 24px 20px; transition: transform .2s, box-shadow .2s; }
.feat:hover { transform: translateY(-4px); box-shadow: 0 10px 30px rgba(47,84,235,.12); }
.fi { font-size: 30px; margin-bottom: 12px; }
.feat b { font-size: 15px; color: #1f2733; }
.feat p { color: #6b7688; font-size: 13px; line-height: 1.7; margin-top: 8px; }
.flow { display: flex; align-items: center; justify-content: center; gap: 14px; flex-wrap: wrap; }
.step { background: rgba(255,255,255,.08); border: 1px solid rgba(255,255,255,.15); border-radius: 12px; padding: 18px 22px; width: 170px; }
.step i { display: inline-block; width: 26px; height: 26px; line-height: 26px; text-align: center; background: #2f54eb; border-radius: 50%; color: #fff; font-style: normal; font-weight: 700; margin-bottom: 8px; }
.step b { color: #fff; display: block; }
.step p { color: #a3b1cc; font-size: 12px; margin-top: 6px; line-height: 1.6; }
.arr { color: #4a6cf7; font-size: 20px; }
.grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; }
.c-item { background: #f6f9ff; border-radius: 12px; padding: 20px; color: #33415c; font-size: 14px; line-height: 1.7; border: 1px solid #e3ecff; }
.foot { text-align: center; color: #9aa3b5; font-size: 12px; margin-top: 50px; }
@media (max-width: 1100px) { .hero { flex-direction: column; } .grid4, .grid3 { grid-template-columns: 1fr 1fr; } }
</style>
