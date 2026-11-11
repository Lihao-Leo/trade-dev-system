<template>
  <el-card shadow="never" :body-style="{ padding: '22px' }">
    <template #header>🔑 模型与搜索 API 配置<span class="dim" style="margin-left:10px">保存到 config/.env.json（权限600），采集/文案/深挖任务自动读取</span></template>

    <el-form label-position="top" style="max-width:680px" v-loading="loading">
      <!-- 模型厂商下拉 -->
      <el-form-item label="AI 模型厂商（下拉选择，支持国内外主流厂商）">
        <el-select v-model="form.provider" style="width:100%" size="large" @change="onProviderChange">
          <el-option v-for="p in providers" :key="p.id" :value="p.id"
            :label="`${p.name}（默认模型 ${p.model}）${p.configured ? ' ✓已配置' : ''}`">
            <span style="display:flex;justify-content:space-between">
              <span>{{ p.name }}</span>
              <el-tag size="small" :type="p.configured ? 'success' : 'info'" effect="plain">{{ p.configured ? '已配置' : '未配置' }}</el-tag>
            </span>
          </el-option>
        </el-select>
      </el-form-item>
      <el-form-item label="模型名（留空用默认）">
        <el-input v-model="form.model" :placeholder="currentDef?.model" />
      </el-form-item>
      <el-form-item :label="`API Key（${currentDef?.name}）`">
        <el-input v-model="form.api_key" type="password" show-password :placeholder="currentDef?.configured ? currentDef.masked + '（已保存，输入新值可更换）' : '输入 Key'" />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="saveLlm">💾 保存并测试连通</el-button>
        <el-button @click="pingLlm(false)">只测试（用已保存的Key发真实请求）</el-button>
      </el-form-item>

      <el-divider />

      <el-form-item label="Serper API Key（谷歌搜索，免费额度2500次）">
        <el-space>
          <el-tag v-if="serperOk" type="success" effect="plain">已配置 {{ serperMasked }}</el-tag>
        </el-space>
        <el-input v-model="serperKey" type="password" show-password placeholder="在 serper.dev 注册获取" style="margin-top:6px" />
        <el-button style="margin-top:8px" @click="saveSerper">保存 Serper Key</el-button>
      </el-form-item>
    </el-form>

    <el-alert v-if="!hasLlm" style="margin-top:16px" type="error" :closable="false"
      title="⚠️ 未配置任何 LLM：AI 解析/官网判断/文案生成/邮箱抽取均已降级，仅保留搜索与规则能力" />
    <el-alert v-if="testResult" style="margin-top:12px" :type="testResult.ok ? 'success' : 'error'" :closable="false" :title="testResult.msg" />
    <el-alert style="margin-top:12px" type="info" :closable="false"
      title="安全说明：Key 仅存本机 config/.env.json（chmod 600）；任务执行时后端读取，前端只显示掩码。切换厂商即刻生效，无需重启。" />
  </el-card>
</template>
<script setup>
import { ref, computed, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../api'
const providers = ref([]); const loading = ref(true); const testResult = ref(null)
const form = reactive({ provider: '', model: '', api_key: '' })
const serperKey = ref(''); const serperOk = ref(false); const serperMasked = ref('')
const hasLlm = computed(() => providers.value.some(p => p.configured))
const currentDef = computed(() => providers.value.find(p => p.id === form.provider))
async function load() {
  const { data } = await http.get('/settings')
  providers.value = data.providers
  serperOk.value = data.serper_ok; serperMasked.value = data.serper_masked
  if (!form.provider && data.active) form.provider = data.active
  else if (!form.provider && providers.value.length) form.provider = providers.value[0].id
  const cur = providers.value.find(p => p.id === form.provider)
  form.model = data.llm_model || cur?.model || ''
  loading.value = false
}
function onProviderChange() {
  const cur = providers.value.find(p => p.id === form.provider)
  form.model = cur?.model || ''
  form.api_key = ''
}
async function saveLlm() {
  const { data } = await http.post('/settings', { provider: form.provider, api_key: form.api_key, model: form.model })
  if (!data.ok) return ElMessage.warning(data.msg)
  ElMessage.success('已保存')
  form.api_key = ''
  await load()
  pingLlm(true)
}
async function pingLlm(silent = false) {
  const { data } = await http.post('/llm/test', { provider: form.provider })
  testResult.value = data
  if (!silent) data.ok ? ElMessage.success('✅ ' + data.msg) : ElMessage.error('❌ ' + data.msg)
}
async function saveSerper() {
  if (!serperKey.value) return ElMessage.warning('请输入 Serper Key')
  await http.post('/settings', { serper_key: serperKey.value })
  serperKey.value = ''
  ElMessage.success('Serper Key 已保存'); load()
}
onMounted(load)
</script>
<style scoped>
.dim { color: #9aa3b5; font-size: 13px; font-weight: 400; }
</style>
