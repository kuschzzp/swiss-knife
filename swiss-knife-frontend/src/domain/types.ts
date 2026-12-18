/**
 * 前后端公开数据契约。
 * 这些类型只描述接口与领域数据，不依赖 Vue、路由或具体页面，供服务与功能模块共同使用。
 */
/** 当前会话的最小账号表示，不包含密码、渠道密钥或私人素材数据。 */
export interface Account {
  username: string
  is_superuser: boolean
  avatar_url?: string
  must_change_password?: boolean
}

/** 会话与每日额度；未登录时user/quota为空，管理员的limit/remaining为空表示不限额。 */
export interface Session {
  settings?: {
    image_retention_days: number
    login_captcha_enabled?: boolean
    register_captcha_enabled?: boolean
  }
  user: Account | null
  quota: {
    limit: number | null
    remaining: number | null
    free_remaining?: number | null
    credit_balance?: number
    credit_reserved?: number
    credit_available?: number
  } | null
}

export type ImageQuality = 'auto' | 'low' | 'medium' | 'high' | 'xhigh' | 'max'
export type ImageBackground = 'auto' | 'opaque' | 'transparent'
export type ImageOutputFormat = 'png' | 'webp' | 'jpeg'
export type ImageComplexity = 'low' | 'medium' | 'high'
export type ImageModeration = 'auto' | 'low'
export type ImageInputFidelity = 'high' | 'low'

/** 可保存、校验和重新套用的一份完整生成参数；model是本站模型标识。 */
export interface DrawingOptions {
  model: string
  size: string
  count: number
  quality: ImageQuality
  background: ImageBackground
  output_format: ImageOutputFormat
  output_compression: number | null
  complexity: ImageComplexity | null
  moderation: ImageModeration
  input_fidelity: ImageInputFidelity | null
}

/** 一个渠道独立提供的能力组合，多个variant的属性不能交叉组合使用。 */
export interface ModelVariant {
  sizes: string[]
  max_images: number
  supports_reference: boolean
  max_references?: number
  quality_options: Exclude<ImageQuality, 'auto'>[]
  background_options: Exclude<ImageBackground, 'auto'>[]
  output_formats?: ImageOutputFormat[]
  supports_output_compression?: boolean
  complexity_options?: ImageComplexity[]
  moderation_options?: ImageModeration[]
  supports_input_fidelity?: boolean
  supports_mask?: boolean
  supports_markup?: boolean
  supports_custom_size?: boolean
}

export interface Model {
  id: number | string
  name: string
  channel_id?: number | null
  channel_display_name?: string
  /** 上游真实模型名，仅用于识别历史配方或模型映射，不是请求路由的唯一依据。 */
  upstream_model?: string
  supports_reference: boolean
  max_references?: number
  sizes: string[]
  max_images: number
  quality_options: Exclude<ImageQuality, 'auto'>[]
  background_options: Exclude<ImageBackground, 'auto'>[]
  output_formats?: ImageOutputFormat[]
  supports_output_compression?: boolean
  complexity_options?: ImageComplexity[]
  moderation_options?: ImageModeration[]
  supports_input_fidelity?: boolean
  supports_mask?: boolean
  supports_markup?: boolean
  supports_custom_size?: boolean
  /** 兼容旧接口时可省略；新接口借此表达同名模型在不同渠道上的能力差异。 */
  variants?: ModelVariant[]
}

export interface PromptTemplate {
  id: number | string
  name: string
  category: string
  prompt: string
  requires_reference: boolean
  example_image_url: string | null
}

/** uncertain 仅兼容历史响应，界面统一显示失败；服务端会收敛为 failed。 */
export type JobStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'uncertain'

export interface JobImage {
  id: number | string
  url: string
  download_url: string
}

/** 任务响应快照，图片地址经服务端身份验证读取；保留期限由服务端终态决定。 */
export interface Job {
  id: string
  channel_id?: number | null
  prompt: string
  model_name: string
  size: string
  count: number
  status: JobStatus
  created_at: string
  /** 排队或执行中的任务尚未开始计算七天保留期，因此可以为空。 */
  expires_at: string | null
  error: string | null
  images: JobImage[]
  /** 上游真实模型名，仅用于识别历史配方或模型映射，不是请求路由的唯一依据。 */
  upstream_model?: string
  started_at?: string | null
  finished_at?: string | null
  duration_seconds?: number | null
  has_reference?: boolean
  reference_count?: number
  has_mask?: boolean
  has_markup?: boolean
  quality?: ImageQuality
  background?: ImageBackground
  output_format?: ImageOutputFormat
  output_compression?: number | null
  complexity?: ImageComplexity | null
  moderation?: ImageModeration
  input_fidelity?: ImageInputFidelity | null
  usage?: Record<string, unknown>
  actual?: Record<string, unknown>
}

/** 草稿内的参考图按顺序提交；素材与原图共用同一文件列表。 */
export interface DraftReference {
  id: string
  file: File
  source: 'upload' | 'asset' | 'edit'
  assetId?: string | null
  /** 缺失配方整组重传时，暂存该文件在原配方中的位置。 */
  recipeSlot?: number
}

/** 分页只返回是否存在下一页，不在客户端推测尚未查询的总数。 */
export interface JobPage {
  items: Job[]
  next_page: number | null
  total: number
  page: number
  page_size: number
}

/** 验证码开启时提交当前浏览器取得的一次性挑战，服务端按最新配置校验。 */
export interface CaptchaVerification {
  captcha_id?: string
  captcha_answer?: string
}
export interface RegistrationVerification extends CaptchaVerification {
  password_confirmation: string
}
/** 验证码图片不包含可通过接口直接读取的答案字段。 */
export interface RegistrationCaptcha {
  id: string
  image: string
  expires_at: string
}
