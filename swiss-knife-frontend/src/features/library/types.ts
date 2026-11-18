/** 灵感素材领域的请求与响应契约；与后端公开 JSON 字段保持一致。 */
import type { DrawingOptions } from '../../domain/types'

export type TemplateValues = Record<string, string>
export type LibraryView = 'discover' | 'favorites' | 'assets' | 'recipes'
export type ApplyMode = 'replace' | 'append'
/** 可填写变量的定义；key 是占位符名，label 只用于显示。 */
export interface LibraryField {
  key: string
  label: string
  type: 'text' | 'select' | 'textarea'
  default?: string
  options?: string[]
  required?: boolean
}
/** 素材的实际图片；完整原图与缩略图分开，列表不会下载全部大图。 */
export interface LibraryMedia {
  url: string
  thumbnail_url: string
  width: number
  height: number
  role: 'result' | 'reference'
}
/** 已发布案例的公开表示，来源与许可随内容一起保留。 */
export interface LibraryItem {
  id: string
  title: string
  description: string
  category: string
  tags: string[]
  prompt: string
  fields: LibraryField[]
  requires_reference: boolean
  cover_url: string | null
  /** 示意封面与真实案例分开标记，避免把插图当成生成结果。 */
  cover_kind: 'illustration' | 'example'
  source_name: string
  source_url: string
  author: string
  license: string
  source_id?: string
  source_revision?: string
  original_prompt?: string
  /** 样式模板的封面对应真实案例，独立于同类别的通用模板。 */
  cover_case?: {
    id: number
    title: string
    original_prompt: string
    author: string
    source_url: string
    requires_reference: boolean
  }
  source_image_unavailable?: boolean
  prompt_variants?: {
    label: string
    prompt: string
    original_prompt: string
    fields: LibraryField[]
    requires_reference?: boolean
  }[]
  images?: LibraryMedia[]
  reference_images?: LibraryMedia[]
  favorite: boolean
  created_at?: string
}
/** 服务端分页列表；facets 是筛选选项统计，不等于当前页数量。 */
export interface LibraryPage {
  items: LibraryItem[]
  total: number
  page: number
  page_size: number
  next_page: number | null
  facets: {
    categories: { name: string; count: number }[]
    sources?: { name: string; count: number }[]
  }
}
export type AssetKind = 'person' | 'product' | 'scene' | 'style' | 'pose' | 'other'
/** 个人持久素材；url 指向需要本人会话的图片接口，不是公开静态地址。 */
export interface LibraryAsset {
  id: string
  name: string
  kind: AssetKind
  url: string
  created_at: string
  size_bytes: number
}
/** 素材配额均由后端统计；前端展示上限，不凭当前页推算用量。 */
export interface AssetPage {
  items: LibraryAsset[]
  usage: { count: number; max_count: number; bytes: number; max_bytes: number }
}
/** 私人创作配方，与七天任务生命周期分离。 */
export interface LibraryRecipe {
  id: string
  name: string
  prompt: string
  options: DrawingOptions
  reference_asset_id: string | null
  reference_asset?: LibraryAsset | null
  reference_asset_ids?: string[]
  reference_assets?: (LibraryAsset | null)[]
  reference_descriptions?: string[]
  reference_missing_count?: number
  required_reference_count?: number
  /** 原素材已删除时仍保留配方，并要求重新上传参考图。 */
  reference_missing?: boolean
  /** 即使未持久保存临时图片，配方仍记住生成时需要参考图。 */
  requires_reference?: boolean
  template_id: string | null
  values: TemplateValues
  created_at: string
}
export interface RecipePage {
  items: LibraryRecipe[]
  total: number
  max_count: number
}

/** 保存配方的输入独立于响应，避免把服务端计算的缺失状态或素材 URL 再传回。 */
export interface RecipeInput {
  name: string
  prompt: string
  options: DrawingOptions
  reference_asset_id: string | null
  reference_asset_ids?: string[]
  reference_descriptions?: string[]
  required_reference_count?: number
  requires_reference: boolean
  template_id: string | null
  values: TemplateValues
}
