/** 管理端灵感条目契约：复用公开字段，仅补充审核状态与可编辑草稿。 */
import type { LibraryField, LibraryItem, LibraryPage } from '../../library/types'

export type CatalogStatus = 'published' | 'draft'
export type LibrarySource = 'banana' | 'gpt-image' | 'youmind' | 'tdeh'
export interface AdminLibraryItem extends LibraryItem {
  status: CatalogStatus
}
export interface AdminLibraryPage extends Omit<LibraryPage, 'items'> {
  items: AdminLibraryItem[]
}
export interface LibraryEditDraft {
  title: string
  description: string
  category: string
  prompt: string
  fields: LibraryField[]
}
export interface LibraryImportResult {
  inserted: number
  updated: number
}
