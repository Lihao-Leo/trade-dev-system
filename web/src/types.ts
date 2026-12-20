/** 与后端 SQLAlchemy 模型一一对应的类型定义 */

export interface Lead {
  id: number
  company: string
  contact: string
  title: string
  email: string
  email_valid: string
  email_verified_at: string
  email_source_url?: string    // 邮箱证据链：来源页面URL
  email_evidence?: string      // 邮箱证据链：原文片段
  enrich_trace?: string        // Agent深挖轨迹（JSON数组字符串）
  phone: string
  address: string
  note: string
  is_partner: number
  replied: number
  website: string
  industry: string
  province: string
  source: string
  pol?: string            // 起运港/地（航线狙击）
  pod?: string            // 目的港/地
  lane?: string           // 航线，如 上海→汉堡
  commodity?: string      // 商品类型
  volume?: string         // 出运量描述
  last_ship_at?: string   // 最近出运日期
  score: number
  status: string
  send_count: number
  created_at: string
}

export interface Copy {
  id: number
  lead_id: number
  subject: string
  body: string
  status: 'pending' | 'confirmed' | 'rejected' | 'sent'
  created_at: string
  company?: string
  contact?: string
  email?: string
}

export interface CollectTask {
  id: number
  channel: string
  keyword: string
  status: 'running' | 'done' | 'failed' | 'breaker'
  new_leads: number
  msg: string
  created_at: string
}

export interface ChannelCfg {
  id: number
  name: string
  fetcher: string
  parser: string
  interval: number
  daily_cap: number
  enabled: boolean
  breaker: boolean
  today_count: number
}

export interface PromptTpl {
  id: number
  name: string
  scene: string
  system: string
  user_template: string
  selling_points: string
  cta_exit_url: string
  cta_import_url: string
  track_base: string
  is_active: boolean
  updated_at: string
}

export interface SendLog {
  id: number
  lead_id: number
  copy_id: number
  subject: string
  status: 'sent' | 'bounce' | 'reply'
  sent_at: string
  company?: string
  email?: string
}

export interface FollowUp {
  id: number
  lead_id: number
  type: string
  content: string
  next_action: string
  next_at: string
  created_at: string
}

export interface ListResp<T> { total: number; items: T[] }

export interface TrendPoint { date: string; count: number }
export interface ChannelState { name: string; count: number; cap: number; state: string }

export interface StatsResp {
  by_status: Record<string, number>
  trend: TrendPoint[]
  email_valid_rate: number
  dedup_rate: number
  kpi?: { leads_total: number; today_new: number; new_7d: number; up_7d: number; copies_pending: number; ready: number }
  today_channels: ChannelState[]
  sources?: { source: string; count: number }[]
}

export interface SankeyResp {
  nodes: { name: string }[]
  links: { source: string; target: string; value: number }[]
}

export interface RadarResp {
  indicators: { name: string; max: number }[]
  series: { name: string; value: number[] }[]
}

export interface EmailSource { url: string; snippet: string }

export interface EnrichResult {
  company: string
  website?: string
  emails?: string[]
  phones?: string[]
  mobiles?: string[]
  address?: string
  msg?: string
  source_urls?: string[]
  email_sources?: Record<string, EmailSource>
  trace?: string[]
  confidence?: string
}

export interface BatchStatus {
  ok?: boolean
  running: boolean
  kind: string
  done: number
  total: number
  current: string
  found: number
  msg: string
}

export interface CleanupStatus extends BatchStatus { no_email: number }

export interface SmartResult { found: number; emailed: number }
export interface SmartStatus { running: boolean; log: string[]; result: SmartResult | null }

export interface SendBatchStatus { running: boolean; sent: number; total: number; current: string; failed: number }

export interface SendQueueItem { copy_id: number; lead_id: number; company: string; email: string; subject: string; email_valid: string }

export interface SendCfg {
  smtp_host: string
  smtp_port: number
  smtp_user: string
  smtp_pass: string
  smtp_from: string
  daily_cap: number
  configured: boolean
  imap_host?: string
  imap_port?: number
  imap_user?: string
  imap_pass?: string
  imap_configured?: boolean
}

export interface SuppressionItem { id: number; email: string; reason: string; created_at: string }

export type MailClass = 'inquiry' | 'unsubscribe' | 'auto' | 'noise'

export interface InboundMail {
  id: number
  msg_id: string
  from_email: string
  from_name: string
  subject: string
  snippet: string
  classification: MailClass
  intent: string
  lead_id: number | null
  draft_reply: string   // JSON: {"subject","body"}
  status: 'pending' | 'done' | 'ignored'
  created_at: string
  company?: string
}

export interface InboxScanStatus { running: boolean; msg: string; scanned: number; new: number }

export interface AutopilotCfg {
  AP_ENABLED: boolean
  AP_TIME: string
  AP_ENRICH_LIMIT: number
  AP_VERIFY_LIMIT: number
  AP_COPY_LIMIT: number
  IMAP_SCAN_INTERVAL: number
}

export interface AutopilotResp { cfg: AutopilotCfg; last_run: string; worker: BatchStatus }

export interface ProviderCfg { id: string; name: string; model: string; configured: boolean; masked: string; key_field: string }
export interface SettingsResp { providers: ProviderCfg[]; active: string; llm_model: string; serper_ok: boolean; serper_masked: string; bol_ok?: boolean; bol_masked?: string }

export interface ImportResult { ok: boolean; total: number; imported: number; dup: number; invalid: { line: number; reason: string }[]; invalid_count: number }

export interface AuthStatus { authorized: boolean; healthy?: boolean; saved_at?: string; age_hours?: number }

export interface LaneSummary {
  lane: string
  leads: number
  with_email: number
  partners: number
  top_commodities: string
  last_ship_at: string
}
export interface LaneSummaryResp { items: LaneSummary[]; lanes_total: number; intel_total: number; intel_china: number }

export interface LaneIntel {
  id: number
  mode: string
  pol_country: string
  pod_country: string
  pol_port: string
  pod_port: string
  lane: string
  commodity: string
  volume: string
  hs_code: string
  is_china_origin: number
  post_date: string
  valid_until: string
  raw_text: string
  source: string
  created_at: string
}
