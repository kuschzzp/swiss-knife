/** 管理端复用公开素材字段，额外维护可见性和订阅来源配置。 */
import type { LibraryItem, LibraryPage } from '../../library/types'

export type CatalogStatus = 'published' | 'hidden'
export interface AdminLibraryItem extends LibraryItem {
  status: CatalogStatus
}
export interface AdminLibraryPage extends Omit<LibraryPage, 'items'> {
  items: AdminLibraryItem[]
}

/** 订阅源状态由服务器统一维护，前端不自行下载整库或推算同步结果。 */
export interface MaterialSource {
  id: string
  name: string
  url: string
  homepage: string
  enabled: boolean
  built_in: boolean
  sync_interval_hours: number
  item_count: number
  last_synced_at: string | null
  next_sync_at: string | null
  last_error: string
  syncing: boolean
}
export type SourceDraft = Pick<
  MaterialSource,
  'name' | 'url' | 'homepage' | 'enabled' | 'sync_interval_hours'
>
export interface SourceSyncResult {
  inserted: number
  updated: number
  removed: number
  total: number
  source: MaterialSource
}
