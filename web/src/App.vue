<template>
  <div v-if="$route.path === '/login'" style="height:100vh"><router-view /></div>
  <el-container v-else style="height:100vh">
    <el-aside width="220px" class="side">
      <div class="logo">🌍 润衡·外贸客户开发系统</div>
      <el-menu :default-active="$route.path" router class="side-menu" background-color="transparent" text-color="#a3b1cc" active-text-color="#fff">
        <el-menu-item index="/">📊 数据驾驶舱</el-menu-item>
        <el-menu-item index="/search">🔍 智能拓客</el-menu-item>
        <el-menu-item index="/leads">👥 客户线索池</el-menu-item>
        <el-menu-item index="/copies">✍️ 营销文案</el-menu-item>
        <el-menu-item index="/tasks">🕷️ 采集任务</el-menu-item>
        <el-menu-item index="/channels">🛠️ 渠道与合规</el-menu-item>
        <el-menu-item index="/prompt">🎯 触达策略库</el-menu-item>
        <el-menu-item index="/sends">📧 发送记录</el-menu-item>
        <el-menu-item index="/settings">🔑 API配置</el-menu-item>
      </el-menu>
      <div class="side-foot">v1.0 · 上海润衡国际物流</div>
    </el-aside>
    <el-container>
      <el-header class="topbar">
        <span class="crumb">{{ $route.meta.title }}</span>
        <div class="top-right">
          <span style="margin-right:12px;color:#666;font-size:13px">{{ username }}</span>
          <el-link type="info" style="margin-right:16px" @click="logout">退出</el-link>
          <el-tag type="success" effect="dark" size="small" style="margin-right:16px">系统运行中</el-tag>
          <el-avatar style="background:#2f54eb">润</el-avatar>
        </div>
      </el-header>
      <el-main class="main">
        <router-view v-slot="{ Component }">
          <transition name="fade-slide" mode="out-in"><component :is="Component" /></transition>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>
<script setup>
import { useRouter } from 'vue-router'
const username = localStorage.getItem('username') || ''
const router = useRouter()
function logout() {
  localStorage.removeItem('token'); localStorage.removeItem('username')
  router.push('/login')
}
</script>
<style>
:root {
  --brand: #2f54eb; --brand-light: #e6efff; --brand-grad: linear-gradient(135deg, #2f54eb 0%, #1d39c4 100%);
  --bg: #f4f6fb; --card: #ffffff; --text: #1f2733; --text-2: #6b7688; --text-3: #9aa3b5;
  --radius: 12px; --shadow: 0 1px 3px rgba(31,42,68,.06), 0 4px 16px rgba(31,42,68,.06);
  --shadow-hover: 0 6px 24px rgba(47,84,235,.16);
}
body { margin:0; font-family: "PingFang SC","Microsoft YaHei",sans-serif; color: var(--text); background: var(--bg); }
* { box-sizing: border-box; }
/* 卡片质感 */
.el-card { border-radius: var(--radius); border: 1px solid #eef1f7; box-shadow: var(--shadow); transition: box-shadow .25s ease, transform .25s ease; }
.el-card:hover { box-shadow: var(--shadow-hover); }
.el-card__header { font-weight: 600; border-bottom: 1px solid #f0f3f9; padding: 14px 20px; }
/* 表格精修 */
.el-table { --el-table-header-bg-color: #f7f9fd; --el-table-row-hover-bg-color: #f4f8ff; border-radius: 8px; }
.el-table th.el-table__cell { font-weight: 600; color: var(--text-2); font-size: 13px; }
.el-table td.el-table__cell { font-size: 13px; }
/* 按钮与输入 */
.el-button { border-radius: 8px; font-weight: 500; }
.el-button--primary { background: var(--brand); }
.el-button--primary:hover { background: #1d39c4; }
.el-input__wrapper, .el-select__wrapper, .el-textarea__inner { border-radius: 8px; }
/* 标签 */
.el-tag { border-radius: 6px; font-weight: 500; }
/* 分页 */
.el-pagination.is-background .el-pager li { border-radius: 6px; }
/* 滚动条 */
::-webkit-scrollbar { width: 8px; height: 8px; }
::-webkit-scrollbar-thumb { background: #d3d9e6; border-radius: 4px; }
::-webkit-scrollbar-thumb:hover { background: #b7c0d4; }
::-webkit-scrollbar-track { background: transparent; }
/* 菜单动效 */
.side-menu .el-menu-item { transition: background .2s, padding-left .2s; }
.side-menu .el-menu-item:hover { background: rgba(47,84,235,.25); }
/* 页面切换动效 */
.fade-slide-enter-active { transition: opacity .15s ease; }
.fade-slide-leave-active { display: none; }
.fade-slide-enter-from { opacity: 0; }
/* KPI 卡片 */
.kpi-card { position: relative; overflow: hidden; }
.kpi-card::after { content: ""; position: absolute; right: -30px; top: -30px; width: 110px; height: 110px;
  border-radius: 50%; background: var(--kpi-glow, rgba(47,84,235,.08)); }
/* 状态徽标呼吸灯 */
.dot.pulse { animation: pulse 1.6s ease-in-out infinite; }
@keyframes pulse { 0%,100% { box-shadow: 0 0 0 0 rgba(82,196,26,.35); } 50% { box-shadow: 0 0 0 6px rgba(82,196,26,0); } }
.side { background: linear-gradient(180deg,#16243d,#1c2f4f); }
.logo { color:#fff; font-weight:700; font-size:15px; padding:22px 18px; letter-spacing:1px; }
.side-menu { border:none; }
.side-menu .el-menu-item { height:46px; margin:4px 10px; border-radius:9px; font-size:14px; }
.side-menu .el-menu-item.is-active { background:#2f54eb; }
.side-foot { position:absolute; bottom:16px; left:18px; color:#5a6b8c; font-size:12px; }
.topbar { background:rgba(255,255,255,.85); backdrop-filter: blur(10px); display:flex; align-items:center; justify-content:space-between; box-shadow:0 1px 4px rgba(0,21,41,.06); position:sticky; top:0; z-index:10; }
.crumb { font-weight:600; font-size:16px; }
.top-right { display:flex; align-items:center; }
.main { background:var(--bg); overflow:auto; padding:24px; }
.el-card { border-radius:10px; border:none; }
</style>
