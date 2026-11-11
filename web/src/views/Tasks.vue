<template>
  <div>
    <el-card shadow="never" style="margin-bottom:16px">
      <div style="display:flex;align-items:center;gap:14px">
        <el-button type="primary" @click="dlg = true">＋ 新建采集任务</el-button>
        <el-button @click="importCustoms" :loading="customsLoading">📁 海关公示页HTML导入</el-button>
        <el-statistic title="今日任务" :value="rows.length" title-style="font-size:12px" />
        <el-statistic title="成功" :value="rows.filter(r=>r.status==='done').length" title-style="font-size:12px" />
        <el-statistic title="熔断" :value="rows.filter(r=>r.status==='breaker').length" title-style="font-size:12px" />
        <el-tag type="warning" effect="plain" style="margin-left:auto">频率纪律：探迹≥10s · 政采网≥25s · 名录≥15s · 连续3次失败当日熔断（代码级强制）</el-tag>
      </div>
    </el-card>
    <el-card shadow="never">
      <el-timeline style="margin-top:6px">
        <el-timeline-item v-for="t in rows" :key="t.id"
          :timestamp="t.created_at?.slice(0,16)?.replace('T',' ')"
          :type="{ done: 'success', running: 'primary', failed: 'danger', breaker: 'warning' }[t.status]">
          <div class="t-card">
            <div class="t-head">
              <el-tag effect="dark" size="small">{{ t.channel }}</el-tag>
              <b>{{ t.keyword }}</b>
              <el-tag :type="{ done: 'success', running: 'primary', failed: 'danger', breaker: 'warning' }[t.status]" effect="plain" size="small" style="margin-left:auto">{{ st[t.status] }}</el-tag>
            </div>
            <div class="t-msg">💬 {{ t.msg }}</div>
            <div v-if="t.status === 'done'" class="t-result">✨ 新增线索 <b style="color:#52c41a">{{ t.new_leads }}</b> 条</div>
          </div>
        </el-timeline-item>
      </el-timeline>
    </el-card>
    <el-dialog v-model="dlg" title="新建采集任务" width="480">
      <el-form label-width="90px">
        <el-form-item label="渠道">
          <el-select v-model="form.channel" style="width:100%">
            <el-option v-for="c in channels" :key="c" :label="c" :value="c" :disabled="c === '招投标'" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="form.channel === '搜索发现'" label="行业">
          <el-select v-model="form.industry" style="width:100%">
            <el-option v-for="i in industries" :key="i" :label="i" :value="i" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="form.channel === '搜索发现'" label="地区">
          <el-select v-model="form.province" style="width:100%">
            <el-option v-for="p in provinces" :key="p" :label="p" :value="p" />
          </el-select>
        </el-form-item>
        <el-form-item v-else label="搜索词"><el-input v-model="form.keyword" placeholder="如：机械设备 外贸" /></el-form-item>
        <el-alert v-if="form.channel === '招投标'" type="warning" :closable="false" title="招投标渠道今日已熔断（连续3次频控429），明日自动恢复或到渠道页手动重置" />
      </el-form>
      <template #footer><el-button @click="dlg = false">取消</el-button><el-button type="primary" @click="create">创建</el-button></template>
    </el-dialog>
  </div>
</template>
<script setup>
import { ref, reactive, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../api'
const st = { done: '完成', running: '运行中', failed: '失败', breaker: '熔断' }
const channels = ['搜索发现', '货运展会', '海关认证', '探迹', '政采网', '招投标', '企业名录', '跨境魔方']
const rows = ref([]); const dlg = ref(false)
const form = reactive({ channel: '搜索发现', keyword: '', industry: '机械设备', province: '苏州' })
const industries = ['电子元器件','机械设备','纺织服装','五金工具','汽配','家居用品','LED照明','包装材料','医疗器械','化工原料']
const provinces = ['苏州','宁波','东莞','佛山','青岛','无锡','泉州','温州','台州','常州']
async function load() { rows.value = (await http.get('/tasks')).data.items }
async function create() {
  if (form.channel === '搜索发现') {
    const { data } = await http.post(`/tasks/${form.channel}/run?industry=${encodeURIComponent(form.industry)}&province=${encodeURIComponent(form.province)}`)
    if (!data.ok) return ElMessage.warning(data.msg)
    dlg.value = false
    ElMessage.success('搜索发现已启动（Serper 谷歌查询）')
    pollTimer = setInterval(async () => { await load() }, 5000)
    setTimeout(() => { clearInterval(pollTimer); load() }, 30000)
    return
  }
  if (!form.keyword) return ElMessage.warning('请输入搜索词')
  if (form.channel === '探迹') {
    const { data } = await http.post(`/tasks/${form.channel}/run?keyword=${encodeURIComponent(form.keyword)}&max_cards=10`)
    if (!data.ok) return ElMessage.warning(data.msg)
    dlg.value = false
    ElMessage.success('真实采集已启动，浏览器窗口将自动弹出，请勿关闭')
    pollTimer = setInterval(async () => {
      await load()
      const top = rows.value[0]
      if (top && (top.status === 'done' || top.status === 'failed')) { clearInterval(pollTimer); load() }
    }, 6000)
  } else {
    await http.post('/tasks', form); ElMessage.success('任务已登记（该渠道演示模式）'); dlg.value = false; load()
  }
}
let pollTimer = null
const customsLoading = ref(false)
async function importCustoms() {
  customsLoading.value = true
  try {
    const { data } = await http.post('/customs/import-html')
    data.ok ? ElMessage.success(data.msg) : ElMessage.warning(data.msg)
    load()
  } finally { customsLoading.value = false }
}
onMounted(load)
onUnmounted(() => pollTimer && clearInterval(pollTimer))
</script>
<style scoped>
.t-card { background: #f6f8fc; border-radius: 10px; padding: 12px 16px; }
.t-head { display: flex; align-items: center; gap: 10px; }
.t-msg { color: #666; font-size: 13px; margin-top: 8px; }
.t-result { font-size: 13px; margin-top: 4px; }
</style>
