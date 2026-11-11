<template>
  <el-card shadow="never" :body-style="{ padding: '16px' }">
    <el-row :gutter="12" style="margin-bottom:14px">
      <el-col :span="8"><el-input v-model="f.q" placeholder="搜索 公司名 / 联系人" clearable @keyup.enter="load">
        <template #prefix>🔍</template></el-input></el-col>
      <el-col :span="4">
        <el-select v-model="f.industry" placeholder="行业" clearable style="width:100%">
          <el-option v-for="i in industries" :key="i" :label="i" :value="i" /></el-select></el-col>
      <el-col :span="4">
        <el-select v-model="f.province" placeholder="省份" clearable style="width:100%">
          <el-option v-for="p in provinces" :key="p" :label="p" :value="p" /></el-select></el-col>
      <el-col :span="4">
        <el-select v-model="f.source" placeholder="来源渠道" clearable style="width:100%">
          <el-option v-for="s2 in sources" :key="s2" :label="s2" :value="s2" /></el-select></el-col>
      <el-col :span="4" style="display:flex;gap:8px">
        <el-button type="primary" @click="load">查询</el-button><el-button @click="reset">重置</el-button></el-col>
    </el-row>
    <el-tabs v-model="f.status" @tab-change="f.page = 1; load()">
      <el-tab-pane name=""><template #label>全部 <el-badge :value="counts.all || ''" /></template></el-tab-pane>
      <el-tab-pane name="new"><template #label>新线索 <el-badge :value="counts.new || ''" /></template></el-tab-pane>
      <el-tab-pane name="HAS_EMAIL"><template #label>有邮箱 <el-badge :value="counts.has_email || ''" /></template></el-tab-pane>
      <el-tab-pane name="PARTNER"><template #label>🤝 已合作</template></el-tab-pane>
      <el-tab-pane name="REPLIED"><template #label>💬 已回复</template></el-tab-pane>
      <el-tab-pane name="copying"><template #label>文案生成中 <el-badge :value="counts.copying || ''" /></template></el-tab-pane>
      <el-tab-pane name="ready"><template #label>可发信 <el-badge :value="counts.ready || ''" /></template></el-tab-pane>
      <el-tab-pane name="blacklist"><template #label>黑名单</template></el-tab-pane>
    </el-tabs>
    <el-table :data="rows" @selection-change="s2 => sel = s2" :row-style="{ cursor: 'pointer' }" @row-click="r => drawer = r">
      <el-table-column type="selection" width="42" />
      <el-table-column label="公司" min-width="260">
        <template #default="{ row }">
          <div class="co"><div class="co-logo">{{ row.company[0] }}</div>
            <div><div style="font-weight:600">{{ row.company }} <el-tag v-if="row.is_partner" size="small" type="success" effect="dark">🤝 已合作</el-tag><el-tag v-if="row.replied" size="small" type="warning" effect="plain">已回复</el-tag></div>
              <div class="dim">{{ row.industry }} · {{ row.province }}</div></div></div>
        </template>
      </el-table-column>
      <el-table-column label="决策人" width="130">
        <template #default="{ row }">{{ row.contact }}<div class="dim">{{ row.title }}</div></template>
      </el-table-column>
      <el-table-column label="企业邮箱" min-width="200">
        <template #default="{ row }">
          <el-space>
            <span v-if="row.email" style="font-size:13px">{{ row.email }}</span>
            <el-tag v-else size="small" type="danger" effect="plain">缺邮箱</el-tag>
            <el-tooltip v-if="row.email" :content="vTip[row.email_valid] || '未校验'" placement="top">
              <span class="vdot" :class="'v-' + (row.email_valid || 'none')"></span>
            </el-tooltip>
          </el-space>
        </template>
      </el-table-column>
      <el-table-column prop="source" label="来源" width="100">
        <template #default="{ row }"><el-tag size="small" effect="light">{{ row.source }}</el-tag></template>
      </el-table-column>
      <el-table-column label="采集时间" width="110" sortable prop="created_at">
        <template #default="{ row }"><span class="dim">{{ (row.created_at || '').slice(5, 16).replace('T', ' ') }}</span></template>
      </el-table-column>
      <el-table-column prop="score" label="评分" width="110" sortable>
        <template #default="{ row }">
          <el-rate :model-value="row.score / 20" disabled size="small" /><span class="dim">{{ row.score }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="status" label="状态" width="110">
        <template #default="{ row }"><el-tag :type="stType[row.status]" effect="dark" size="small">{{ st[row.status] }}</el-tag></template>
      </el-table-column>
      <el-table-column label="操作" width="180" fixed="right">
        <template #default="{ row }">
          <el-button v-if="!row.email" link type="warning" @click.stop="findEmail(row)">找邮箱</el-button>
          <el-tooltip :content="row.email ? '生成个性化开发信' : '无邮箱不可生成，请先深挖找邮箱'" placement="top">
            <span><el-button link type="primary" @click.stop="genCopy([row.id])" :disabled="row.status==='blacklist' || !row.email">生成文案</el-button></span>
          </el-tooltip>
          <el-button link @click.stop="drawer = row">详情</el-button>
          <el-popconfirm :title="row.is_partner ? '取消合作标记？' : '标记为已合作客户？（将不再发送开发信）'" @confirm="togglePartner(row)">
            <template #reference><el-button link :type="row.is_partner ? 'success' : 'default'" @click.stop>{{ row.is_partner ? '合作中' : '标合作' }}</el-button></template>
          </el-popconfirm>
          <el-popconfirm title="加入黑名单后永不触达？" @confirm="black(row.id)">
            <template #reference><el-button link type="danger" @click.stop>拉黑</el-button></template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </el-table>
    <div style="display:flex;justify-content:space-between;margin-top:14px">
      <el-space>
        <el-tooltip content="仅对有邮箱的线索生成" placement="top">
          <span><el-button type="success" :disabled="!sel.some(r => r.email)" @click="genCopy(sel.filter(r => r.email).map(r => r.id))">批量生成文案 ({{ sel.filter(r => r.email).length }})</el-button></span>
        </el-tooltip>
        <el-button type="primary" plain @click="addDlg = true">＋ 新增客户</el-button>
        <el-button @click="impDlg = true">📥 导入CSV</el-button>
        <el-button>导出CSV</el-button>
        <el-button type="warning" :loading="digRunning" @click="batchDig">🤖 Agent批量深挖</el-button>
        <el-button type="info" :disabled="!rows.some(r => r.email)" @click="batchVerify">✅ 批量校验邮箱</el-button>
        <el-popconfirm :title="`缺邮箱线索先补挖一轮，仍无邮箱将删除（4并发约需 ${Math.ceil(cleanCount * 15 / 60 / 4)} 分钟），确认？`" width="320" @confirm="runCleanup">
          <template #reference><el-button type="danger" plain :disabled="cleanCount === 0">🧹 清理无邮箱({{ cleanCount }})</el-button></template>
        </el-popconfirm>
        <el-tag v-if="digRunning" type="warning" size="small">{{ digStatus.current }} ({{ digStatus.done }}/{{ digStatus.total }})</el-tag>
      </el-space>
      <el-pagination v-model:current-page="f.page" v-model:page-size="f.size" :page-sizes="[10, 20, 50, 100]" :total="total"
        layout="total, sizes, prev, pager, next, jumper" background @current-change="load" @size-change="f.page = 1; load()" />
    </div>
    <el-dialog v-model="addDlg" title="＋ 手动录入客户" width="520">
      <el-form label-position="top" size="default">
        <el-row :gutter="12">
          <el-col :span="16"><el-form-item label="公司名称 *"><el-input v-model="addForm.company" /></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="合作状态">
            <el-select v-model="addForm.is_partner" style="width:100%">
              <el-option label="未合作（可触达）" :value="0" /><el-option label="已合作（不发开发信）" :value="1" />
            </el-select>
          </el-form-item></el-col>
        </el-row>
        <el-row :gutter="12">
          <el-col :span="12"><el-form-item label="联系人"><el-input v-model="addForm.contact" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="职位"><el-input v-model="addForm.title" /></el-form-item></el-col>
        </el-row>
        <el-row :gutter="12">
          <el-col :span="12"><el-form-item label="企业邮箱"><el-input v-model="addForm.email" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="电话"><el-input v-model="addForm.phone" /></el-form-item></el-col>
        </el-row>
        <el-row :gutter="12">
          <el-col :span="12"><el-form-item label="官网"><el-input v-model="addForm.website" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="行业"><el-input v-model="addForm.industry" /></el-form-item></el-col>
        </el-row>
        <el-row :gutter="12">
          <el-col :span="12"><el-form-item label="省份/城市"><el-input v-model="addForm.province" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="备注"><el-input v-model="addForm.note" /></el-form-item></el-col>
        </el-row>
      </el-form>
      <el-alert type="info" :closable="false" title="录入后自动同步云端数据库 · 来源标注「手动录入」· 如为已合作客户将自动排除批量发送" />
      <template #footer>
        <el-button @click="addDlg = false">取消</el-button>
        <el-button type="primary" :loading="addLoading" @click="createManual">保存并同步云端</el-button>
      </template>
    </el-dialog>
    <el-dialog v-model="impDlg" title="📥 导入客户线索（CSV）" width="560">
      <el-alert type="info" :closable="false" style="margin-bottom:14px"
        title="1. 下载模板按格式填写（必须包含「公司名称」列）· 2. 文件不超过 10MB · 3. 邮箱格式会自动校验 · 4. 与现有线索去重 · 5. 来源标注「手动导入」" />
      <el-space style="margin-bottom:14px">
        <el-button type="success" plain @click="downloadTpl">⬇️ 下载导入模板</el-button>
      </el-space>
      <el-upload drag :auto-upload="false" :limit="1" accept=".csv"
        :on-change="f => { impFile = f.raw; if (f.raw.size > 10*1024*1024) { ElMessage.error('文件超过10MB限制'); impDlg = false } }">
        <el-icon style="font-size:40px;color:#c0c4cc"><svg viewBox="0 0 1024 1024" width="40" height="40" fill="currentColor"><path d="M544 864V672h128L512 480 352 672h128v192z"/><path d="M888 680v160c0 4.4-3.6 8-8 8H144c-4.4 0-8-3.6-8-8V680c0-4.4 3.6-8 8-8h48c4.4 0 8 3.6 8 8v104h672V680c0-4.4 3.6-8 8-8h48c4.4 0 8 3.6 8 8z"/></svg></el-icon>
        <div class="el-upload__text">拖拽 CSV 文件到此处，或 <em>点击选择文件</em></div>
      </el-upload>
      <el-alert v-if="impResult" style="margin-top:12px" :type="impResult.imported > 0 ? 'success' : 'warning'" :closable="false">
        <div>导入完成：成功 <b>{{ impResult.imported }}</b> 条 · 重复跳过 {{ impResult.dup }} 条 · 格式问题 {{ impResult.invalid_count }} 条</div>
        <div v-for="(iv, i) in (impResult.invalid || []).slice(0, 5)" :key="i" style="font-size:12px;color:#d48806">第 {{ iv.line }} 行：{{ iv.reason }}</div>
      </el-alert>
      <template #footer>
        <el-button @click="impDlg = false">关闭</el-button>
        <el-button type="primary" :loading="impLoading" @click="doImport">开始导入</el-button>
      </template>
    </el-dialog>
    <el-drawer v-model="drawer" :title="drawer?.company" size="440px" @open="drawer && loadFu(drawer.id)">
      <template v-if="drawer">
        <div class="d-head"><div class="co-logo big">{{ drawer.company[0] }}</div>
          <div><div style="font-weight:700">{{ drawer.company }}</div><div class="dim">{{ drawer.industry }} · {{ drawer.province }}</div></div></div>
        <el-descriptions :column="1" border style="margin-top:14px">
          <el-descriptions-item label="联系人">{{ drawer.contact }}（{{ drawer.title }}）</el-descriptions-item>
          <el-descriptions-item label="企业邮箱">{{ drawer.email || '待挖掘' }}</el-descriptions-item>
          <el-descriptions-item label="电话">{{ drawer.phone || '—' }}</el-descriptions-item>
          <el-descriptions-item label="来源渠道">{{ drawer.source }}</el-descriptions-item>
          <el-descriptions-item label="评分">{{ drawer.score }}</el-descriptions-item>
          <el-descriptions-item label="历史发送">{{ drawer.send_count || 0 }} 次</el-descriptions-item>
          <el-descriptions-item label="入库时间">{{ drawer.created_at?.slice(0, 10) }}</el-descriptions-item>
        </el-descriptions>
        <div style="font-weight:600;margin:16px 0 8px">线索时间线</div>
        <el-timeline>
          <el-timeline-item timestamp="采集入库" type="primary" />
          <el-timeline-item timestamp="邮箱校验通过（格式+MX）" type="primary" />
          <el-timeline-item :timestamp="drawer.status === 'ready' ? '文案已确认' : '文案生成中'" :type="drawer.status === 'ready' ? 'success' : 'warning'" />
        </el-timeline>
        <el-button type="primary" style="width:100%;margin-bottom:14px" @click="genCopy([drawer.id])" :disabled="drawer.status === 'blacklist' || !drawer.email">为该客户生成文案</el-button>
        <div style="font-weight:600;margin:14px 0 8px">跟进记录 <el-button link size="small" @click="loadFu(drawer.id)">刷新</el-button></div>
        <el-form inline size="small">
          <el-select v-model="fu.type" style="width:90px">
            <el-option v-for="t2 in ['回复','电话','微信','拜访','邮件','备注']" :key="t2" :label="t2" :value="t2" />
          </el-select>
          <el-input v-model="fu.next_action" placeholder="下一步动作(选填)" style="width:140px;margin-left:6px" />
        </el-form>
        <el-input type="textarea" :rows="2" v-model="fu.content" placeholder="跟进内容：如客户回复有意向，询问了中东航线价格…" style="margin:8px 0" />
        <el-button size="small" type="primary" @click="addFu">＋ 添加跟进</el-button>
        <el-timeline style="margin-top:12px">
          <el-timeline-item v-for="f2 in fuList" :key="f2.id"
            :timestamp="`${f2.created_at?.slice(5, 16)?.replace('T',' ')} · ${f2.type}`"
            :type="{ '回复': 'success', '电话': 'primary' }[f2.type] || 'info'">
            {{ f2.content }}
            <div v-if="f2.next_action" class="dim" style="color:#fa8c16;font-size:12px">⏭ 下一步：{{ f2.next_action }} {{ f2.next_at || '' }}</div>
          </el-timeline-item>
        </el-timeline>
      </template>
    </el-drawer>
  </el-card>
</template>
<script setup>
import { ref, reactive, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../api'
const industries = ['机械设备','纺织服装','电子元器件','五金工具','汽配','家居用品','LED照明','包装材料']
const provinces = ['江苏','浙江','广东','山东','上海','安徽','福建','河北']
const sources = ['探迹','政采网','跨境魔方','企业名录','招投标']
const st = { new: '新线索', copying: '文案中', ready: '可发信', blacklist: '黑名单' }
const stType = { new: 'primary', copying: 'warning', ready: 'success', blacklist: 'info' }
const f = reactive({ q: '', industry: '', province: '', source: '', status: '', page: 1, size: 10 })
const rows = ref([]); const total = ref(0); const sel = ref([]); const drawer = ref(null)
const counts = ref({})
async function load() {
  const params = { ...f }
  if (params.status === 'HAS_EMAIL') { params.status = ''; params.has_email = 1 }
  if (params.status === 'PARTNER') { params.status = ''; params.partner = 1 }
  if (params.status === 'REPLIED') { params.status = ''; params.partner = -1; params.replied = 1 }
  const { data } = await http.get('/leads', { params })
  rows.value = data.items; total.value = data.total
  counts.value.has_email = rows.value.filter(r => r.email).length
  const dash = (await http.get('/stats')).data.by_status
  counts.value = { all: data.total, ...dash }
  const cs = (await http.get('/cleanup/status')).data
  cleanCount.value = cs.no_email
}
function reset() { Object.assign(f, { q: '', industry: '', province: '', source: '', page: 1 }); load() }
async function black(id) { await http.post(`/leads/${id}/blacklist`); ElMessage.success('已加入黑名单'); load() }
async function genCopy(ids) { const { data } = await http.post('/copies/generate-v2', { lead_ids: ids }); ElMessage.success(`已按提示词模板生成 ${data.generated} 条（${data.mode}）`); load() }
async function togglePartner(row) {
  await http.post(`/leads/${row.id}/partner?val=${row.is_partner ? 0 : 1}`)
  ElMessage.success(row.is_partner ? '已取消合作标记' : '已标记为合作客户，批量发送将自动排除')
  load()
}
async function findEmail(row) {
  ElMessage.info('正在从官网/搜索引擎挖掘邮箱…')
  const { data } = await http.post(`/leads/${row.id}/find-email`)
  data.ok ? ElMessage.success(`${data.msg}（来源：${data.via}）`) : ElMessage.warning(data.msg)
  load()
}
const vTip = { valid: '✅ 有效可触达：已确认此邮箱真实存在，可直接开发', catchall: '🟡 可尝试触达：对方服务器未拒绝，建议正常开发', invalid: '❌ 无效地址：已确认不存在，请勿使用', free: '免费个人邮箱：公司合规规则禁用', greylist: '⏳ 暂时无法确认，稍后重新校验', unknown: '❓ 对方不允许检测，可按正常流程尝试' }
const digRunning = ref(false); const digStatus = ref({})
const addDlg = ref(false); const addLoading = ref(false)
const addForm = reactive({ company: '', contact: '', title: '', email: '', phone: '', website: '', industry: '', province: '', note: '', is_partner: 0 })
async function createManual() {
  if (!addForm.company.trim()) return ElMessage.warning('公司名称必填')
  addLoading.value = true
  try {
    const { data } = await http.post('/leads/manual', addForm)
    if (!data.ok) return ElMessage.warning(data.msg)
    ElMessage.success(data.msg)
    Object.assign(addForm, { company: '', contact: '', title: '', email: '', phone: '', website: '', industry: '', province: '', note: '', is_partner: 0 })
    addDlg.value = false; load()
  } finally { addLoading.value = false }
}
const impDlg = ref(false); const impFile = ref(null); const impLoading = ref(false); const impResult = ref(null)
function downloadTpl() {
  http.get('/import/template', { responseType: 'blob' }).then(r => {
    const a = document.createElement('a')
    a.href = URL.createObjectURL(r.data); a.download = '线索导入模板.csv'; a.click()
  })
}
async function doImport() {
  if (!impFile.value) return ElMessage.warning('请先选择 CSV 文件')
  impLoading.value = true; impResult.value = null
  const fd = new FormData(); fd.append('file', impFile.value)
  try {
    const { data } = await http.post('/import', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
    impResult.value = data
    ElMessage.success(`导入完成：新增 ${data.imported} 条，跳过重复 ${data.dup} 条`)
    load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '导入失败')
  } finally { impLoading.value = false }
}
const cleanCount = ref(0)
async function runCleanup() {
  const { data } = await http.post('/cleanup-no-email')
  if (!data.ok) return ElMessage.warning(data.msg)
  ElMessage.success('清理已启动：补挖一轮→仍无邮箱删除（后台限频运行）')
  const timer = setInterval(async () => {
    const s2 = (await http.get('/cleanup/status')).data
    cleanCount.value = s2.no_email
    if (!s2.running) { clearInterval(timer); load(); ElMessage.success('清理完成') }
  }, 30000)
}
const fu = reactive({ type: '跟进', content: '', next_action: '' })
const fuList = ref([])
async function loadFu(id) { fuList.value = (await http.get(`/followups/${id}`)).data.items }
async function addFu() {
  if (!fu.content) return ElMessage.warning('请填写跟进内容')
  await http.post('/followups', { lead_id: drawer.value.id, type: fu.type, content: fu.content, next_action: fu.next_action })
  ElMessage.success('已记录跟进')
  fu.content = ''; fu.next_action = ''
  loadFu(drawer.value.id)
}
async function batchVerify() {
  const { data } = await http.post('/verify-batch?limit=20')
  data.ok ? ElMessage.success(data.msg) : ElMessage.warning(data.msg)
  setTimeout(load, 15000); setTimeout(load, 60000)
}
let digTimer = null
async function batchDig() {
  const { data } = await http.post('/enrich-batch?limit=10')
  if (!data.ok) return ElMessage.warning(data.msg)
  ElMessage.success('批量深挖已启动：高评分缺邮箱线索优先，每条间隔≥20s')
  digRunning.value = true
  digTimer = setInterval(async () => {
    digStatus.value = (await http.get('/enrich-batch/status')).data
    if (!digStatus.value.running) { clearInterval(digTimer); digRunning.value = false; load(); ElMessage.success('深挖完成，线索已补全') }
  }, 5000)
}
onMounted(load)
</script>
<style scoped>
.co { display: flex; align-items: center; gap: 10px; }
.co-logo { width: 36px; height: 36px; border-radius: 8px; background: #e6efff; color: #2f54eb; font-weight: 700; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.co-logo.big { width: 52px; height: 52px; font-size: 22px; }
.d-head { display: flex; gap: 12px; align-items: center; }
.dim { color: #9aa3b5; font-size: 12px; }
.vdot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
.v-valid { background: #52c41a; }
.v-catchall { background: #faad14; }
.v-invalid { background: #f5222d; }
.v-free { background: #999; }
.v-greylist, .v-unknown { background: #d9d9d9; }
.v-none { background: #eee; border: 1px dashed #ccc; }
:deep(.el-badge__content) { background: #2f54eb; }
</style>
