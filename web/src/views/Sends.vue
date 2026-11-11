<template>
  <div>
    <el-card shadow="never" :body-style="{ padding: '16px' }" style="margin-bottom:16px">
      <div style="display:flex;align-items:center;gap:12px">
        <el-button type="primary" :loading="sending" :disabled="!selQueue.length" @click="batchSend">📧 批量发送选中({{ selQueue.length }})</el-button>
        <el-button @click="cfgDlg = true">⚙️ 企业邮箱配置{{ cfg.configured ? '（已配置）' : '（未配置）' }}</el-button>
        <el-tag type="warning" effect="plain">安全阀：仅发「文案已确认 + 邮箱有效/存疑」· 日上限 {{ cfg.daily_cap || 80 }} 封 · 随机间隔6-12s</el-tag>
        <span v-if="st.running" style="margin-left:auto;color:#d48806">{{ st.current }} ({{ st.sent }}/{{ st.total }}{{ st.failed ? '，失败' + st.failed : '' }})</span>
      </div>
      <el-table :data="queue" @selection-change="s2 => selQueue = s2" size="default" style="margin-top:14px" v-if="queue.length">
        <el-table-column type="selection" width="42" />
        <el-table-column prop="company" label="待发送客户" min-width="200" />
        <el-table-column prop="email" label="邮箱" min-width="180" />
        <el-table-column prop="subject" label="已确认主题" min-width="240" />
        <el-table-column prop="email_valid" label="邮箱状态" width="110">
          <template #default="{ row }"><el-tag size="small" :type="row.email_valid === 'valid' ? 'success' : 'warning'" effect="plain">{{ row.email_valid === 'valid' ? '✅ 有效' : '🟡 存疑' }}</el-tag></template>
        </el-table-column>
      </el-table>
      <el-alert v-else type="success" :closable="false" style="margin-top:14px"
        title="待发送队列为空：没有「已确认文案 + 有效邮箱」等待发送的客户（生成文案→人工确认后，队列自动出现）" />
    </el-card>
    <el-card shadow="never" :body-style="{ padding: '16px' }">
      <template #header><span>📧 发送记录</span></template>
      <el-table :data="rows">
        <el-table-column label="客户" min-width="200">
          <template #default="{ row }"><b>{{ row.company }}</b></template>
        </el-table-column>
        <el-table-column prop="email" label="发送邮箱" min-width="180" />
        <el-table-column prop="subject" label="邮件主题" min-width="240" />
        <el-table-column prop="status" label="状态" width="110">
          <template #default="{ row }"><el-tag :type="{ sent: 'success', bounce: 'danger', reply: 'primary' }[row.status]" effect="plain">{{ { sent: '已发送', bounce: '退信', reply: '已回复' }[row.status] }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="sent_at" label="时间" width="160"><template #default="{ row }">{{ row.sent_at?.slice(0, 16)?.replace('T', ' ') }}</template></el-table-column>
      </el-table>
      <el-pagination style="margin-top:14px" v-model:current-page="page" :page-size="15" :total="total" layout="total, prev, pager, next" @current-change="load" />
      <el-empty v-if="!rows.length" description="暂无发送记录" />
    </el-card>

    <el-dialog v-model="cfgDlg" title="⚙️ 企业邮箱 SMTP 配置" width="520">
      <el-form label-position="top">
        <el-row :gutter="12">
          <el-col :span="16"><el-form-item label="SMTP 服务器"><el-input v-model="cfgForm.smtp_host" placeholder="smtp.exmail.qq.com" /></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="端口"><el-input v-model.number="cfgForm.smtp_port" placeholder="465" /></el-form-item></el-col>
        </el-row>
        <el-form-item label="邮箱账号"><el-input v-model="cfgForm.smtp_user" placeholder="sales@yourcompany.com" /></el-form-item>
        <el-form-item label="密码/授权码"><el-input v-model="cfgForm.smtp_pass" type="password" show-password :placeholder="cfg.smtp_pass ? '已保存，留空则不修改' : '企业邮箱密码或专用授权码'" /></el-form-item>
        <el-form-item label="发件人显示"><el-input v-model="cfgForm.smtp_from" placeholder="默认同邮箱账号" /></el-form-item>
        <el-form-item label="每日发送上限（封）"><el-input-number v-model="cfgForm.daily_cap" :min="10" :max="200" /></el-form-item>
      </el-form>
      <el-alert type="success" :closable="false" title="腾讯企业邮：smtp.exmail.qq.com:465(SSL) · 密码使用客户端专用密码 · 发信通道已验证可用" />
      <el-divider style="margin:14px 0" />
      <div style="display:flex;gap:10px;align-items:center">
        <el-input v-model="testTo" placeholder="接收测试邮件的地址（默认发给自己）" style="flex:1" />
        <el-button type="success" :loading="testSending" @click="sendTest">📨 发送真实测试邮件</el-button>
      </div>
      <el-alert v-if="testResult" style="margin-top:10px" :type="testResult.ok ? 'success' : 'error'" :closable="false"
        :title="testResult.msg" />
      <template #footer>
        <el-button @click="testConn">测试连接</el-button>
        <el-button type="primary" @click="saveCfg">保存配置</el-button>
      </template>
    </el-dialog>
  </div>
</template>
<script setup>
import { ref, reactive, onMounted, onUnmounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../api'
const rows = ref([]); const total = ref(0); const page = ref(1)
const queue = ref([]); const selQueue = ref([]); const evMap = ref({})
async function loadEvents() {
  const m = {}
  for (const r of rows.value.filter(r => r.status === 'sent').slice(0, 15)) {
    try { const { data } = await http.get(`/send-events/${r.id}`)
      if (data.items.length) m[r.id] = data.items.map(e => ({ open: '👀 打开', click_exit: '🖱️ 点击出口', click_import: '🖱️ 点击进口' }[e.event] || e.event)).join(' / ')
    } catch {}
  }
  evMap.value = m
}
const cfgDlg = ref(false); const sending = ref(false)
const cfg = ref({}); const st = ref({})
const cfgForm = reactive({ smtp_host: '', smtp_port: 465, smtp_user: '', smtp_pass: '', smtp_from: '', daily_cap: 80 })
const testTo = ref(''); const testSending = ref(false); const testResult = ref(null)
async function sendTest() {
  testSending.value = true; testResult.value = null
  try {
    const { data } = await http.post('/send-config/send-test', { to: testTo.value || undefined })
    testResult.value = data
  } finally { testSending.value = false }
}
let timer = null
async function load() {
  const { data } = await http.get('/sends', { params: { page: page.value, size: 15 } })
  rows.value = data.items; total.value = data.total
  queue.value = (await http.get('/send-queue')).data.items
}
async function loadCfg() {
  cfg.value = (await http.get('/send-config')).data
  Object.assign(cfgForm, { smtp_host: cfg.value.smtp_host, smtp_port: cfg.value.smtp_port || 465,
    smtp_user: cfg.value.smtp_user, smtp_from: cfg.value.smtp_from, daily_cap: cfg.value.daily_cap || 80 })
}
async function saveCfg() { await http.post('/send-config', cfgForm); ElMessage.success('已保存'); cfgDlg.value = false; loadCfg() }
async function testConn() {
  await http.post('/send-config', cfgForm)
  const { data } = await http.post('/send-config/test')
  if (data.ok) ElMessage.success('✅ 测试成功：' + data.msg)
  else ElMessageBox.alert(data.msg, '❌ 测试失败（分步诊断）', { confirmButtonText: '知道了', type: 'error' })
}
async function batchSend() {
  const ids = selQueue.value.map(r => r.copy_id)
  if (!ids.length) return ElMessage.warning('请先勾选要发送的记录')
  const { data } = await http.post('/send-batch', ids)
  if (!data.ok) return ElMessage.warning(data.msg)
  sending.value = true; ElMessage.success(data.msg)
  timer = setInterval(async () => {
    st.value = (await http.get('/send-batch/status')).data
    if (!st.value.running) { clearInterval(timer); sending.value = false; load(); loadQueue(); loadEvents(); ElMessage.success(`发送完成：成功 ${st.value.sent}，失败 ${st.value.failed}`) }
  }, 5000)
}
async function loadQueue() { queue.value = (await http.get('/send-queue')).data.items }
onMounted(() => { load(); loadCfg(); loadQueue(); loadEvents() })
onUnmounted(() => timer && clearInterval(timer))
</script>
