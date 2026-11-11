<template>
  <div>
    <el-row :gutter="16">
      <el-col :span="7">
        <el-card shadow="never" header="🤖 AI 拓客助手（一句话说清你的目标）">
          <el-input type="textarea" :rows="4" v-model="goal"
            placeholder="例：帮我找苏州做电子元器件出口的工厂&#10;例：宁波生产汽配的外贸公司&#10;例：广东中山做灯具出口的厂家" />
          <el-button type="primary" style="width:100%;margin-top:12px" :loading="running" @click="start">
            {{ running ? 'AI 拓客进行中…' : '🚀 启动 AI 拓客' }}
          </el-button>
          <el-alert style="margin-top:12px" type="info" :closable="false"
            title="AI 会自动完成：解析目标 → 谷歌搜企业 → 逐家官网核验 → 挖邮箱 → SMTP校验 → 入线索池" />
          <el-divider />
          <div class="dim">或直接指定参数：</div>
          <el-form label-position="top" size="default" style="margin-top:8px">
            <el-form-item label="行业">
              <el-select v-model="qIndustry" style="width:100%" filterable allow-create default-first-option placeholder="可选可输入">
                <el-option v-for="i in industries" :key="i" :label="i" :value="i" />
              </el-select>
            </el-form-item>
            <el-form-item label="地区">
              <el-select v-model="qProvince" style="width:100%" filterable allow-create default-first-option placeholder="可选可输入，含全国">
                <el-option v-for="p in provinces" :key="p" :label="p" :value="p" />
              </el-select>
            </el-form-item>
            <el-button style="width:100%" @click="startFixed">按参数搜索</el-button>
          </el-form>
        </el-card>
      </el-col>
      <el-col :span="17">
        <el-card shadow="never" header="📡 拓客实时过程">
          <div class="log-box">
            <div v-for="(l, i) in logs" :key="i" :class="{ 'log-err': l.includes('❌'), 'log-ok': l.includes('✅') }">{{ l }}</div>
            <div v-if="!logs.length" class="dim">输入目标并启动后，这里实时显示 AI 拓客的每一步</div>
          </div>
          <el-result v-if="result && !running" :icon="result.emailed > 0 ? 'success' : 'info'"
            :title="result.emailed > 0 ? `拓客完成：${result.emailed} 家可触达客户已入池` : '本轮未获有效邮箱'"
            :sub-title="`发现 ${result.found} 家企业 · 可到「客户线索池 → 有邮箱」查看详情`">
            <template #extra>
              <el-button type="primary" @click="$router.push('/leads')">去线索池查看</el-button>
            </template>
          </el-result>
        </el-card>
        <el-card shadow="never" style="margin-top:16px" header="🔎 企业深挖（输入任意公司名，挖官网/邮箱/电话/地址）">
          <el-space>
            <el-input v-model="digName" placeholder="如：上海某某机械设备有限公司" style="width:320px" @keyup.enter="dig" />
            <el-button type="primary" :loading="digging" @click="dig">深挖</el-button>
          </el-space>
          <el-descriptions v-if="digResult" :column="2" border style="margin-top:14px">
            <el-descriptions-item label="官网">{{ digResult.website || '未识别' }}</el-descriptions-item>
            <el-descriptions-item label="企业邮箱">{{ digResult.emails.length ? digResult.emails.join(' / ') : '公开源未找到' }}</el-descriptions-item>
            <el-descriptions-item label="电话（座机/400）">{{ digResult.phones.length ? digResult.phones.join(' / ') : '—' }}</el-descriptions-item>
            <el-descriptions-item label="地址">{{ digResult.address || '—' }}</el-descriptions-item>
            <el-descriptions-item label="信息来源" :span="2">
              <el-link v-for="u in digResult.source_urls.slice(0,4)" :key="u" :href="u" target="_blank" style="margin-right:10px;font-size:12px">{{ u.slice(0, 50) }}</el-link>
            </el-descriptions-item>
          </el-descriptions>
          <div v-if="digResult" class="dim" style="margin-top:8px">{{ digResult.msg }} · 个人手机号按合规规则自动剔除</div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>
<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../api'
const industries = ['电子元器件','机械设备','纺织服装','五金工具','汽配','家居用品','LED照明','包装材料','医疗器械','化工原料','橡胶塑料','仪器仪表','模具','紧固件','轴承','阀门','泵','电机','电线电缆','安防器材','玩具','家具','鞋类','箱包','文具','体育用品','户外用品','宠物用品','母婴用品','乐器']
const provinces = ['全国','苏州','宁波','东莞','佛山','青岛','无锡','泉州','温州','台州','常州','中山','珠海','惠州','嘉兴','绍兴','金华','南通','徐州','烟台','潍坊','洛阳','襄阳','株洲','汕头','揭阳','成都','重庆','武汉','西安','合肥','郑州','石家庄','哈尔滨','长春','大连','厦门','福州','南昌','昆明']
const goal = ref('帮我找苏州做电子元器件出口的工厂')
const running = ref(false); const logs = ref([]); const result = ref(null)
const qIndustry = ref('机械设备'); const qProvince = ref('苏州')
const digName = ref(''); const digging = ref(false); const digResult = ref(null)
let timer = null
function startPoll() {
  running.value = true; logs.value = []; result.value = null
  timer = setInterval(async () => {
    const s = (await http.get('/smart-search/status')).data
    logs.value = s.log
    if (!s.running) {
      clearInterval(timer); running.value = false; result.value = s.result
    }
  }, 3000)
}
async function start() {
  if (!goal.value.trim()) return ElMessage.warning('请描述你的拓客目标')
  const { data } = await http.post('/smart-search', { goal: goal.value })
  if (!data.ok) return ElMessage.warning(data.msg)
  startPoll()
}
async function startFixed() {
  const { data } = await http.post(`/tasks/搜索发现/run?industry=${encodeURIComponent(qIndustry.value)}&province=${encodeURIComponent(qProvince.value)}`)
  if (!data.ok) return ElMessage.warning(data.msg)
  ElMessage.success('已按参数启动搜索发现（深挖校验自动串联），可到「采集任务」看进度')
}
async function dig() {
  if (!digName.value) return ElMessage.warning('请输入公司名')
  digging.value = true; digResult.value = null
  try { digResult.value = (await http.get('/enrich', { params: { company: digName.value } })).data }
  finally { digging.value = false }
}
onMounted(() => {
  http.get('/smart-search/status').then(({ data }) => { logs.value = data.log; running.value = data.running; result.value = data.result })
})
onUnmounted(() => timer && clearInterval(timer))
</script>
<style scoped>
.log-box { height: 260px; overflow: auto; background: #10233f; color: #b7d8b8; font-family: Menlo, monospace; font-size: 13px; border-radius: 8px; padding: 12px 16px; }
.log-err { color: #ff9c6e; }
.log-ok { color: #95d475; }
.dim { color: #9aa3b5; }
</style>
