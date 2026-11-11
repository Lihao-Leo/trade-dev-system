import { createRouter, createWebHistory } from 'vue-router'
import Dashboard from '../views/Dashboard.vue'
import Login from '../views/Login.vue'
import LeadSearch from '../views/LeadSearch.vue'
import Leads from '../views/Leads.vue'
import Copies from '../views/Copies.vue'
import Tasks from '../views/Tasks.vue'
import Channels from '../views/Channels.vue'
import PromptTpl from '../views/PromptTpl.vue'
import Sends from '../views/Sends.vue'
import APIConfig from '../views/APIConfig.vue'
const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', component: Login, meta: { title: '登录', public: true } },
    { path: '/', component: Dashboard, meta: { title: '工作台' } },
    { path: '/search', component: LeadSearch, meta: { title: '智能拓客' } },
    { path: '/leads', component: Leads, meta: { title: '线索管理' } },
    { path: '/copies', component: Copies, meta: { title: '文案管理' } },
    { path: '/tasks', component: Tasks, meta: { title: '采集任务' } },
    { path: '/channels', component: Channels, meta: { title: '渠道与合规' } },
    { path: '/prompt', component: PromptTpl, meta: { title: '提示词模板' } },
    { path: '/sends', component: Sends, meta: { title: '发送记录' } },
    { path: '/settings', component: APIConfig, meta: { title: 'API配置' } },
  ]
})
router.beforeEach((to) => {
  if (!to.meta.public && !localStorage.getItem('token')) return '/login'
  if (to.path === '/login' && localStorage.getItem('token')) return '/'
})
export default router
