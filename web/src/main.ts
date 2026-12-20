import './style.css'
import { ROUTES, startRouter } from './router'
import type { View } from './router'

import LoginView from './views/login'
import DashboardView from './views/dashboard'
import LeadSearchView from './views/leadsearch'
import LanesView from './views/lanes'
import LeadsView from './views/leads'
import CopiesView from './views/copies'
import TasksView from './views/tasks'
import ChannelsView from './views/channels'
import PromptTplView from './views/prompttpl'
import SendsView from './views/sends'
import InboxView from './views/inbox'
import APIConfigView from './views/apiconfig'

const routes: Record<string, View> = {
  '/login': LoginView,
  '/': DashboardView,
  '/search': LeadSearchView,
  '/lanes': LanesView,
  '/leads': LeadsView,
  '/copies': CopiesView,
  '/tasks': TasksView,
  '/channels': ChannelsView,
  '/prompt': PromptTplView,
  '/sends': SendsView,
  '/inbox': InboxView,
  '/settings': APIConfigView,
}
Object.assign(ROUTES, routes)
startRouter()
