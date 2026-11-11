<template>
  <el-card shadow="never" :body-style="{ padding: '16px' }">
    <el-alert type="info" :closable="false" style="margin-bottom:14px"
      title="零密码模式：需要登录的渠道点击「去授权」弹出真实浏览器，手动登录后系统只保存 cookie 会话（不保存密码），之后采集自动携带登录态" />
    <el-table :data="rows">
      <el-table-column label="渠道" width="130">
        <template #default="{ row }"><b>{{ row.name }}</b><div class="dim">{{ needLogin(row) ? '🔒 需登录' : '🌐 无需登录' }}</div></template>
      </el-table-column>
      <el-table-column prop="fetcher" label="抓取方式" width="120">
        <template #default="{ row }"><el-tag effect="plain">{{ { http: 'HTTP直连', playwright: 'Playwright', api: 'API直调' }[row.fetcher] || row.fetcher }}</el-tag></template>
      </el-table-column>
      <el-table-column prop="parser" label="解析模式" width="110">
        <template #default="{ row }"><el-tag :type="{ rules: 'success', hybrid: 'warning', api: 'info' }[row.parser]" effect="plain">{{ { rules: '规则', hybrid: '规则+LLM兜底', api: 'API' }[row.parser] }}</el-tag></template>
      </el-table-column>
      <el-table-column label="授权状态" width="200">
        <template #default="{ row }">
          <template v-if="!needLogin(row)"><el-tag type="info" effect="plain">无需授权</el-tag></template>
          <template v-else-if="auth[row.name]?.authorized">
            <el-tag :type="auth[row.name].healthy ? 'success' : 'danger'" effect="dark" size="small">
              {{ auth[row.name].healthy ? '已授权' : '疑似过期' }}</el-tag>
            <div class="dim">保存于 {{ auth[row.name].saved_at }}（{{ auth[row.name].age_hours }}h 前）</div>
          </template>
          <template v-else><el-tag type="warning" effect="plain">未授权 · 无法采集</el-tag></template>
        </template>
      </el-table-column>
      <el-table-column prop="interval" label="抓取间隔" width="100"><template #default="{ row }">{{ row.interval ? row.interval + 's' : '—' }}</template></el-table-column>
      <el-table-column prop="daily_cap" label="日上限" width="90" />
      <el-table-column label="今日进度" min-width="150">
        <template #default="{ row }"><el-progress :percentage="Math.min(Math.round(row.today_count * 100 / row.daily_cap), 100)" :stroke-width="10" :color="row.breaker ? '#f5222d' : '#2f54eb'" /></template>
      </el-table-column>
      <el-table-column label="熔断" width="90">
        <template #default="{ row }"><el-tag v-if="row.breaker" type="danger" effect="dark">已熔断</el-tag><el-tag v-else type="success" effect="plain">正常</el-tag></template>
      </el-table-column>
      <el-table-column label="操作" width="240" fixed="right">
        <template #default="{ row }">
          <el-switch v-model="row.enabled" active-text="启用" @change="toggle(row)" style="margin-right:8px" />
          <el-button v-if="needLogin(row)" link type="primary" @click="doAuth(row)">去授权</el-button>
          <el-button v-if="row.breaker" link type="warning" @click="resetB(row)">重置熔断</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="authDlg" :title="`🔑 ${authTarget} 授权登录`" width="560">
      <el-steps :active="authStep" align-center>
        <el-step title="弹出浏览器" description="系统打开真实浏览器窗口" />
        <el-step title="手动登录" description="输入账号/验证码/扫码" />
        <el-step title="自动保存会话" description="仅保存 cookie，不保存密码" />
      </el-steps>
      <el-alert style="margin-top:16px" type="success" :closable="false"
        title="授权后：采集任务自动携带该登录态执行；会话一般可维持数天，过期后任务自动暂停并提醒重新授权" />
      <template #footer>
        <el-button @click="authDlg = false">关闭</el-button>
        <el-button type="primary" @click="launchAuth">{{ authStep >= 1 ? '重新打开浏览器' : '打开浏览器并登录' }}</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>
<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../api'
const rows = ref([]); const auth = reactive({})
const authDlg = ref(false); const authTarget = ref(''); const authStep = ref(0)
const needLogin = r => ['探迹', '跨境魔方'].includes(r.name)
async function load() {
  rows.value = (await http.get('/channels')).data.items
  for (const r of rows.value) {
    if (needLogin(r)) auth[r.name] = (await http.get(`/channels/${r.name}/auth-status`)).data
  }
}
function doAuth(r) { authTarget.value = r.name; authStep.value = 0; authDlg.value = true }
async function launchAuth() {
  authStep.value = 1
  await http.post(`/channels/${authTarget.value}/authorize`)
  ElMessage.success('浏览器已弹出，请在窗口中完成登录；系统检测到成功后自动保存会话')
  authStep.value = 2
  setTimeout(async () => { authStep.value = 3; await load() }, 6000)
}
async function toggle(r) { await http.post(`/channels/${r.name}/toggle`); ElMessage.success(`${r.name} 已${r.enabled ? '启用' : '停用'}`) }
async function resetB(r) { await http.post(`/channels/${r.name}/reset-breaker`); ElMessage.success('熔断已重置'); load() }
onMounted(load)
</script>
<style scoped>
.dim { color: #9aa3b5; font-size: 12px; margin-top: 2px; }
</style>
