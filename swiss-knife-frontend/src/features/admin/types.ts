/** 后台管理请求与响应契约；写入模型和展示模型分开定义，避免把密钥或派生状态混回表单。 */
import type {
  ImageBackground,
  ImageComplexity,
  ImageModeration,
  ImageOutputFormat,
  ImageQuality,
  Job,
  JobPage,
  JobStatus,
} from '../../domain/types'

export interface AdminTrend {
  date: string
  label: string
  succeeded: number
  failed: number
  images: number
  submitted: number
}
export interface AdminOverview {
  users: number
  channels: number
  models: number
  queued: number
  running: number
  succeeded_today: number
  failed_today: number
  daily_site_used: number
  daily_site_reserved: number
  trend: AdminTrend[]
  statuses: { status: JobStatus; count: number }[]
  model_usage: { model: string; count: number }[]
  success_rate: number | null
  average_duration_seconds: number | null
  total_images: number
}

/** 密钥仅用于写入；编辑时留空代表保留后端已加密的凭据。 */
export interface ChannelInput {
  name: string
  display_name: string
  protocol: 'openai' | 'gemini'
  base_url: string
  reference_field: 'image' | 'image[]'
  priority: number
  enabled: boolean
  api_key: string
}
/** 渠道响应只返回 has_api_key，不能把真实密钥加载到浏览器。 */
export interface AdminChannel extends Omit<ChannelInput, 'api_key'> {
  id: number
  has_api_key: boolean
  capabilities: ProtocolCapabilities
}
/** 协议目录只描述请求格式与默认地址，不承载第三方服务商或凭据。 */
export interface ChannelProtocol {
  protocol: ChannelInput['protocol']
  label: string
  base_url: string
  capabilities: AdminChannel['capabilities']
}
/** 单个渠道上的完整能力组合，不与其他渠道的配置合并成虚构能力。 */
export interface ModelInput {
  name: string
  channel_id: number
  upstream_model: string
  sizes: string[]
  max_images: number
  enabled: boolean
  is_default: boolean
  supports_reference: boolean
  quality_options: Exclude<ImageQuality, 'auto'>[]
  background_options: Exclude<ImageBackground, 'auto'>[]
  output_formats: ImageOutputFormat[]
  supports_output_compression: boolean
  complexity_options: ImageComplexity[]
  moderation_options: ImageModeration[]
  supports_input_fidelity: boolean
  supports_mask: boolean
  supports_markup: boolean
  supports_custom_size: boolean
  max_references: number
}
export interface AdminModel extends ModelInput {
  id: number
}
/** 目录候选项保留是否已配置、缺失及生图候选标记，避免误判可用性。 */
export interface CatalogModel extends Omit<ModelInput, 'channel_id'> {
  id?: number
  /** 用户手动新增的未保存草稿，区别于只读发现的未勾选候选。 */
  manual?: boolean
  configured: boolean
  image_candidate: boolean
  missing: boolean
}
export interface TemplateInput {
  name: string
  category: string
  prompt: string
  requires_reference: boolean
  enabled: boolean
  order: number
}
export interface AdminTemplate extends TemplateInput {
  id: number
  example_image_url: string | null
  source_job_id?: string | null
  result_count?: number
  reference_count?: number
}
export interface AdminPolicy {
  daily_user_limit: number
  daily_site_limit: number
}

export interface AdminUser {
  id: number
  username: string
  is_superuser: boolean
  is_active: boolean
  created_at: string
  last_login_at: string | null
  must_change_password: boolean
  ban_reason: string
  version: number
  quota: {
    limit: number | null
    daily_limit: number | null
    default_limit: number
    source: 'default' | 'custom' | 'exempt'
    used: number
    reserved: number
    remaining: number | null
    credit_balance?: number
    credit_reserved?: number
    credit_available?: number
    policy_version: number
  }
}
export interface AdminEvent {
  id: number
  actor: string
  target_type: 'user' | 'policy' | 'redemption'
  target_id: number
  action: string
  before: Record<string, unknown>
  after: Record<string, unknown>
  reason: string
  created_at: string
}
export interface AdminUserPage {
  items: AdminUser[]
  total: number
  page: number
  page_size: number
  next_page: number | null
  stats: { total: number; active: number; banned: number; custom: number }
  date: string
}
export interface AdminUserDetail {
  user: AdminUser
  jobs: AdminJob[]
  tasks: { queued: number; running: number }
  events: AdminEvent[]
}
export interface AdminSiteUsage {
  date: string
  used: number
  reserved: number
  remaining: number
  updated_at: string
  reset_at: string
}
export interface AdminQuotaOverview {
  policy: AdminPolicy & { version: number }
  usage: AdminSiteUsage
  following_users: number
  custom_users: number
  events: AdminEvent[]
}
export interface AdminPolicyPreview {
  before: AdminPolicy & { version: number }
  after: AdminPolicy
  following_users: number
  custom_users: number
  usage: AdminSiteUsage
  preview_token: string
}
/** 管理员任务响应补充归属与路由快照，不影响前台任务的公开契约。 */
export interface AdminJob extends Job {
  username: string
  channel_id: number | null
  channel_name: string
  upstream_model: string
  started_at: string | null
  finished_at: string | null
  duration_seconds: number | null
  has_reference: boolean
  actual_count: number
  quota_exempt: boolean
  quality?: ImageQuality
  background?: ImageBackground
}
export interface AdminJobPage extends Omit<JobPage, 'items'> {
  items: AdminJob[]
  total: number
  page: number
  page_size: number
}
export type AdminEditorSelection =
  | { section: 'channels'; item: AdminChannel | null; removing?: boolean }
  | { section: 'templates'; item: AdminTemplate | null; removing?: boolean }

/** 单个请求协议的上限，用于后台参数编辑校验。 */
export interface ProtocolCapabilities {
  max_images: number
  reference: boolean
  quality_options: Exclude<ImageQuality, 'auto'>[]
  background_options: Exclude<ImageBackground, 'auto'>[]
  max_references: number
  output_formats: ImageOutputFormat[]
  output_compression: boolean
  complexity_options: ImageComplexity[]
  moderation_options: ImageModeration[]
  input_fidelity: boolean
  mask: boolean
  markup: boolean
  custom_size: boolean
}
export interface CatalogResponse {
  models: CatalogModel[]
  source: 'remote'
  notice: string
}
