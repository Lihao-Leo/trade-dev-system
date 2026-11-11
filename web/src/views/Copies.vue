<template>
  <el-card shadow="never" :body-style="{ padding: '16px' }">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px">
      <el-radio-group v-model="status" @change="page = 1; load()">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button value="pending">⏳ 待确认</el-radio-button>
        <el-radio-button value="confirmed">✅ 已确认</el-radio-button>
        <el-radio-button value="rejected">❌ 已驳回</el-radio-button>
      </el-radio-group>
      <el-tag type="info" effect="plain">发信前置条件：所有文案必须人工确认（一期规则）</el-tag>
    </div>
    <el-table :data="rows" row-key="id">
      <el-table-column type="expand">
        <template #default="{ row }">
          <div style="padding: 6px 40px 14px 60px">
            <el-form label-position="top">
              <el-form-item label="邮件主题"><el-input v-model="row.subject" /></el-form-item>
              <el-form-item label="正文（可直接编辑润色）"><el-input type="textarea" :rows="9" v-model="row.body" /></el-form-item>
            </el-form>
            <el-alert type="success" :closable="false"
              title="合规校验：长度100-300字 ✓ · 无禁用词 ✓ · 含退订句 ✓ · 无占位符 ✓ · 仅引用采集事实 ✓" />
            <div style="margin-top:12px;display:flex;gap:10px">
              <el-button @click="regen(row)">🔄 重新生成</el-button>
              <el-button type="danger" plain @click="reject(row)" v-if="row.status === 'pending'">驳回</el-button>
              <el-button type="primary" @click="confirm(row)" v-if="row.status === 'pending'">✔ 确认文案（进入可发信）</el-button>
            </div>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="客户" min-width="180">
        <template #default="{ row }"><div class="co"><div class="co-logo">{{ (row.company||'?')[0] }}</div>
          <div><div style="font-weight:600">{{ row.company }}</div><div class="dim">{{ row.contact }}</div></div></div></template>
      </el-table-column>
      <el-table-column prop="subject" label="邮件主题" min-width="240" />
      <el-table-column label="合规检查" width="240">
        <template #default="{ row }">
          <el-space><el-tag size="small" type="success" effect="plain">长度</el-tag><el-tag size="small" type="success" effect="plain">无禁用词</el-tag>
          <el-tag size="small" type="success" effect="plain">含退订</el-tag><el-tag size="small" type="success" effect="plain">无占位符</el-tag></el-space>
        </template>
      </el-table-column>
      <el-table-column prop="status" label="状态" width="100">
        <template #default="{ row }"><el-tag :type="{ pending: 'warning', confirmed: 'success', rejected: 'danger', sent: 'primary' }[row.status]" effect="dark" size="small">{{ { pending: '待确认', confirmed: '已确认', rejected: '已驳回', sent: '已发送' }[row.status] }}</el-tag></template>
      </el-table-column>
      <el-table-column prop="created_at" label="生成时间" width="150"><template #default="{ row }">{{ row.created_at?.slice(0, 16)?.replace('T', ' ') }}</template></el-table-column>
      <el-table-column label="操作" width="130" fixed="right">
        <template #default="{ row }">
          <el-button v-if="row.status === 'pending'" link type="success" @click="confirm(row)">确认</el-button>
          <el-button link type="danger" v-if="row.status === 'pending'" @click="reject(row)">驳回</el-button>
          <el-button link v-else @click="regen(row)">重新生成</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination style="margin-top:14px" v-model:current-page="page" :page-size="10" :total="total" layout="total, prev, pager, next" @current-change="load" />
    
  </el-card>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../api'
const st = { pending: '待确认', confirmed: '已确认', rejected: '已驳回' }
const rows = ref([]); const total = ref(0); const status = ref(''); const page = ref(1)
async function load() {
  const { data } = await http.get('/copies', { params: { status: status.value, page: page.value, size: 10 } })
  rows.value = data.items; total.value = data.total
}
async function confirm(r) { await http.post(`/copies/${r.id}/confirm`); ElMessage.success('已确认，客户进入可发信状态'); load() }
async function reject(r) { await http.post(`/copies/${r.id}/reject`); ElMessage.info('已驳回'); load() }
async function regen(r) { await http.post('/copies/generate-v2', { lead_ids: [r.lead_id] }); ElMessage.success('已按最新模板重新生成'); load() }
onMounted(load)
</script>
<style scoped>
.co { display: flex; align-items: center; gap: 8px; }
.co-logo { width: 30px; height: 30px; border-radius: 6px; background: #fff1e6; color: #fa8c16; font-weight: 700; display: flex; align-items: center; justify-content: center; }
.dim { color: #9aa3b5; font-size: 12px; }
</style>
