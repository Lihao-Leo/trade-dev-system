<template>
  <el-row :gutter="16">
    <el-col :span="8">
      <el-card shadow="never" header="🎯 触达策略库">
        <div v-for="t in list" :key="t.id" class="tpl-item" :class="{ active: t.is_active }" @click="pick(t)">
          <div style="display:flex;align-items:center;gap:8px">
            <b>{{ t.name }}</b>
            <el-tag v-if="t.is_active" type="success" size="small" effect="dark">● 启用中</el-tag>
            <el-tag size="small" effect="plain">{{ t.scene }}</el-tag>
          </div>
          <div class="dim" style="margin-top:4px">更新：{{ t.updated_at?.slice(0, 16)?.replace('T', ' ') }}</div>
        </div>
        <el-button style="width:100%;margin-top:10px" @click="create">＋ 新建策略</el-button>
      </el-card>
    </el-col>
    <el-col :span="16">
      <el-card shadow="never" :body-style="{ padding: '18px' }" v-if="cur.id">
        <template #header>
          <span>编辑：{{ cur.name }}</span>
          <el-space style="float:right">
            <el-button v-if="!cur.is_active" size="small" type="success" @click="activate">启用此策略</el-button>
            <el-button size="small" type="danger" plain :disabled="list.length <= 1" @click="del">删除</el-button>
          </el-space>
        </template>
        <el-form label-position="top" v-loading="loading">
          <el-row :gutter="12">
            <el-col :span="12"><el-form-item label="策略名称"><el-input v-model="cur.name" /></el-form-item></el-col>
            <el-col :span="12"><el-form-item label="适用场景"><el-input v-model="cur.scene" placeholder="如：机械设备首触达 / 老客户二次触达" /></el-form-item></el-col>
          </el-row>
          <el-form-item label="System 提示词（角色设定 + 合规硬规则）">
            <el-input type="textarea" :rows="7" v-model="cur.system" />
          </el-form-item>
          <el-form-item label="User 模板（变量：{company} {contact} {title} {industry} {province} {send_count} {selling_points}）">
            <el-input type="textarea" :rows="8" v-model="cur.user_template" />
          </el-form-item>
          <el-form-item label="我方卖点">
            <el-input type="textarea" :rows="4" v-model="cur.selling_points" />
          </el-form-item>
          <el-divider content-position="left">📧 邮件尾部按钮与追踪（千人千面CTA）</el-divider>
          <el-row :gutter="12">
            <el-col :span="12"><el-form-item label="「了解更多出口 →」落地页">
              <el-input v-model="cur.cta_exit_url" placeholder="https://www.shafob.cn/" />
            </el-form-item></el-col>
            <el-col :span="12"><el-form-item label="「了解更多进口 →」落地页">
              <el-input v-model="cur.cta_import_url" placeholder="https://www.import-580.cn/" />
            </el-form-item></el-col>
          </el-row>
          <el-form-item label="追踪域名（客户点击链接显示的域名，部署上云后改为正式域名）">
            <el-input v-model="cur.track_base" placeholder="http://你的追踪域名:8000" />
          </el-form-item>
          <el-alert type="info" :closable="false" style="margin-bottom:12px"
            title="发出的每封邮件尾部自动带这两个按钮：客户点击 → 系统记录（哪封邮件/哪个客户/哪个按钮）→ 跳转落地页。发送时按「当前启用策略」的链接执行。" />
          <el-button type="primary" @click="save">💾 保存修改</el-button>
          <el-tag style="margin-left:10px" type="info" effect="plain">保存只更新内容；要生效需点「启用此策略」</el-tag>
        </el-form>
      </el-card>
      <el-empty v-else description="从左侧选择一个策略进行编辑" />
    </el-col>
  </el-row>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../api'
const list = ref([]); const cur = ref({}); const loading = ref(false)
async function load() {
  const { data } = await http.get('/prompt-templates')
  list.value = data.items
  if (!cur.value.id && list.value.length) pick(list.value.find(t => t.is_active) || list.value[0])
}
function pick(t) { cur.value = { ...t } }
async function create() {
  const { data } = await http.post('/prompt-templates', { name: '新触达策略', scene: '通用触达' })
  ElMessage.success('已创建，请编辑内容后启用')
  await load(); pick(list.value.find(t => t.id === data.id))
}
async function save() { await http.put(`/prompt-templates/${cur.value.id}`, cur.value); ElMessage.success('已保存'); load() }
async function activate() { const { data } = await http.post(`/prompt-templates/${cur.value.id}/activate`); ElMessage.success(data.msg); load() }
async function del() {
  await ElMessageBox.confirm('确定删除该策略？')
  const { data } = await http.delete(`/prompt-templates/${cur.value.id}`)
  if (!data.ok) return ElMessage.warning(data.msg || '删除失败')
  cur.value = {}; ElMessage.success('已删除'); load()
}
onMounted(load)
</script>
<style scoped>
.tpl-item { border: 1px solid #eef1f7; border-radius: 10px; padding: 12px 14px; margin-bottom: 10px; cursor: pointer; transition: all .2s; }
.tpl-item:hover { border-color: #2f54eb; }
.tpl-item.active { border-color: #2f54eb; background: #f6f9ff; }
.dim { color: #9aa3b5; font-size: 12px; }
</style>
