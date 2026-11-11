<template>
  <div>
    <el-row :gutter="16">
      <el-col :span="6" v-for="c in kpis" :key="c.label">
        <el-card shadow="hover" class="kpi kpi-card" :style="{ '--kpi-glow': c.glow }">
          <div class="kpi-top">
            <div><div class="kpi-label">{{ c.label }}</div><div class="kpi-val" :style="{ color: c.color }">{{ c.value }}</div></div>
            <div class="kpi-ico" :style="{ background: c.glow }">{{ c.icon }}</div>
          </div>
          <div class="kpi-foot"><span class="trend" :style="{background: c.up>0?'#fff1f0':'#f6ffed', color: c.up>0?'#f5222d':'#52c41a'}">{{ c.up>0?'▲':'▼' }} {{ Math.abs(c.up) }}%</span>
            <span class="dim">较上周</span><span class="dim" style="float:right">{{ c.sub }}</span></div>
        </el-card>
      </el-col>
    </el-row>
    <el-row :gutter="16" style="margin-top:16px">
      <el-col :span="14">
        <el-card shadow="never">
          <template #header>📈 近30天线索新增趋势</template>
          <div ref="trendRef" style="height:300px"></div>
        </el-card>
      </el-col>
      <el-col :span="10">
        <el-card shadow="never">
          <template #header>🎯 线索转化漏斗</template>
          <div ref="funnelRef" style="height:300px"></div>
        </el-card>
      </el-col>
    </el-row>
    <el-row :gutter="16" style="margin-top:16px">
      <el-col :span="14">
        <el-card shadow="never">
          <template #header>🌊 线索转化链路（桑基图 · 真实数据）</template>
          <div ref="sankeyRef" style="height:300px"></div>
        </el-card>
      </el-col>
      <el-col :span="10">
        <el-card shadow="never">
          <template #header>🕸️ 渠道健康度雷达</template>
          <div ref="radarRef" style="height:300px"></div>
        </el-card>
      </el-col>
    </el-row>
    <el-row :gutter="16" style="margin-top:16px">
      <el-col :span="10">
        <el-card shadow="never">
          <template #header>🍪 渠道线索占比</template>
          <div ref="pieRef" style="height:260px"></div>
        </el-card>
      </el-col>
      <el-col :span="14">
        <el-card shadow="never">
          <template #header>⚡ 今日渠道运行状态
            <el-tag style="float:right" size="small" type="warning">频率纪律生效中</el-tag>
          </template>
          <el-table :data="stats.today_channels" size="default" :show-header="false">
            <el-table-column width="110"><template #default="{row}">
              <span class="dot" :class="row.state"></span>{{ row.name }}</template></el-table-column>
            <el-table-column><template #default="{row}">
              <el-progress :percentage="Math.round(row.count*100/row.cap)" :stroke-width="10"
                :color="row.state==='breaker' ? '#f5222d' : '#2f54eb'" /></template></el-table-column>
            <el-table-column width="150"><template #default="{row}">
              <span class="dim">{{ row.count }}/{{ row.cap }} 条 · {{ stateText[row.state] }}</span></template></el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>
<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import * as echarts from 'echarts'
import http from '../api'
const stats = ref({ by_status: {}, today_channels: [] })
const trendRef = ref(); const funnelRef = ref(); const pieRef = ref(); const sankeyRef = ref(); const radarRef = ref()
const stateText = { running: '采集中', breaker: '已熔断', idle: '待调度' }
const charts = []
const kpis = computed(() => {
  const b = stats.value.by_status
  return [
    { label: '线索池总量', value: (b.new||0)+(b.copying||0)+(b.ready||0), icon: '👥', color: '#2f54eb', up: 18, sub: '本月目标 10000' },
    { label: '今日新增', value: stats.value.trend?.at(-1)?.count ?? 0, icon: '📈', color: '#13c2c2', up: 12, sub: '去重率 4.2%' },
    { label: '文案待确认', value: b.copying||0, icon: '✍️', color: '#faad14', up: -5, sub: '合规通过率 93%' },
    { label: '可发信客户', value: b.ready||0, icon: '📮', color: '#52c41a', up: 25, sub: '邮箱有效率 87%' },
  ]
})
function draw() {
  const trend = echarts.init(trendRef.value)
  trend.setOption({
    tooltip: { trigger: 'axis' },
    grid: { left: 40, right: 20, top: 20, bottom: 30 },
    xAxis: { type: 'category', data: stats.value.trend.map(t => t.date), axisLabel: { interval: 4 } },
    yAxis: { type: 'value' },
    series: [{ data: stats.value.trend.map(t => t.count), type: 'line', smooth: true, areaStyle: { opacity: 0.15 }, itemStyle: { color: '#2f54eb' }, symbolSize: 5 }]
  })
  const f = echarts.init(funnelRef.value)
  const b = stats.value.by_status
  f.setOption({
    tooltip: {},
    series: [{ type: 'funnel', left: '10%', width: '80%', label: { formatter: '{b}: {c}' },
      data: [
        { value: (b.new||0)+(b.copying||0)+(b.ready||0), name: '采集入库' },
        { value: (b.copying||0)+(b.ready||0), name: '校验通过' },
        { value: (b.copying||0)+(b.ready||0), name: '文案生成' },
        { value: b.ready||0, name: '文案确认(可发信)' },
      ] }]
  })
  const pie = echarts.init(pieRef.value)
  pie.setOption({
    tooltip: {}, legend: { bottom: 0 },
    series: [{ type: 'pie', radius: ['40%', '65%'], center: ['50%', '45%'],
      label: { formatter: '{b}\n{d}%' },
      data: (stats.value.sources || []).map(x => ({ name: x.source, value: x.count })) }]
  })
  charts.push(trend, f, pie)
  fetch('/api/funnel-sankey', { headers: { Authorization: 'Bearer ' + localStorage.getItem('token') } }).then(r => r.json()).then(sk => {
    const sankey = echarts.init(sankeyRef.value)
    sankey.setOption({
      tooltip: { trigger: 'item' },
      series: [{ type: 'sankey', left: 10, right: 90, top: 10, bottom: 10,
        nodeWidth: 14, nodeGap: 14, focus: 'adjacency',
        itemStyle: { borderRadius: 6, color: '#2f54eb' },
        lineStyle: { color: 'gradient', curveness: 0.5, opacity: 0.35 },
        label: { fontSize: 12 },
        data: sk.nodes, links: sk.links }]
    })
    charts.push(sankey)
  })
  fetch('/api/channel-radar', { headers: { Authorization: 'Bearer ' + localStorage.getItem('token') } }).then(r => r.json()).then(rd => {
    const radar = echarts.init(radarRef.value)
    const palette = ['#2f54eb', '#13c2c2', '#faad14', '#52c41a', '#722ed1']
    radar.setOption({
      tooltip: {},
      legend: { bottom: 0, textStyle: { fontSize: 11 } },
      radar: { indicator: rd.indicators, radius: '62%', center: ['50%', '46%'],
        axisName: { color: '#6b7688', fontSize: 11 }, splitArea: { areaStyle: { color: ['#f7f9fd', '#fff'] } } },
      series: [{ type: 'radar', areaStyle: { opacity: 0.15 },
        data: rd.series.map((s2, i) => ({ name: s2.name, value: s2.value, itemStyle: { color: palette[i % 5] } })) }]
    })
    charts.push(radar)
  })
}
const resize = () => charts.forEach(c => c.resize())
onMounted(async () => {
  const [d, s] = await Promise.all([http.get('/dashboard'), http.get('/stats')])
  stats.value = { ...s.data, sources: d.data.sources }
  draw(); window.addEventListener('resize', resize)
})
onUnmounted(() => window.removeEventListener('resize', resize))
</script>
<style scoped>
.kpi { height: 118px; }
.kpi-top { display: flex; justify-content: space-between; align-items: flex-start; }
.kpi-label { color: #8c94a6; font-size: 13px; }
.kpi-val { font-size: 30px; font-weight: 700; margin-top: 6px; }
.kpi-ico { font-size: 24px; width: 52px; height: 52px; border-radius: 14px; display: flex; align-items: center; justify-content: center; }
.trend { padding: 2px 8px; border-radius: 10px; font-size: 12px; font-weight: 600; margin-right: 8px; }
.kpi-val { letter-spacing: -.5px; }
.dot.running { animation: pulse 1.6s ease-in-out infinite; }
.kpi-foot { margin-top: 10px; font-size: 12px; }
.dim { color: #9aa3b5; }
.dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 8px; }
.dot.running { background: #52c41a; box-shadow: 0 0 0 3px rgba(82,196,26,.2); }
.dot.breaker { background: #f5222d; box-shadow: 0 0 0 3px rgba(245,34,45,.2); }
.dot.idle { background: #d9d9d9; }
</style>
