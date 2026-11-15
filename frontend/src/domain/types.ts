export interface Account {
  username: string
  is_superuser: boolean
}

export interface Session {
  user: Account | null
  quota: { limit: number | null; remaining: number | null } | null
}

export type ImageQuality = 'auto' | 'low' | 'medium' | 'high'
export type ImageBackground = 'auto' | 'opaque' | 'transparent'

export interface DrawingOptions {
  model: string
  size: string
  count: number
  quality: ImageQuality
  background: ImageBackground
}

export interface ModelVariant {
  sizes: string[]
  max_images: number
  supports_reference: boolean
  quality_options: Exclude<ImageQuality, 'auto'>[]
  background_options: Exclude<ImageBackground, 'auto'>[]
}

export interface Model {
  id: number | string
  name: string
  supports_reference: boolean
  sizes: string[]
  max_images: number
  quality_options: Exclude<ImageQuality, 'auto'>[]
  background_options: Exclude<ImageBackground, 'auto'>[]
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

export type JobStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'uncertain'

export interface JobImage {
  id: number | string
  url: string
  download_url: string
}

export interface Job {
  id: string
  prompt: string
  model_name: string
  size: string
  count: number
  status: JobStatus
  created_at: string
  expires_at: string | null
  error: string | null
  images: JobImage[]
  upstream_model?: string
  started_at?: string | null
  finished_at?: string | null
  duration_seconds?: number | null
  has_reference?: boolean
  quality?: ImageQuality
  background?: ImageBackground
}

export interface JobPage {
  items: Job[]
  next_page: number | null
}
