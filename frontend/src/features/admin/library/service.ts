/** 管理端灵感 API：路由拼接集中在此，不让组件直接处理 HTTP 方法。 */
import { adminApi } from '../service'
import type {
  AdminLibraryItem,
  AdminLibraryPage,
  CatalogStatus,
  LibraryEditDraft,
  LibraryImportResult,
  LibrarySource,
} from './types'

export const adminLibraryService = {
  /** 分页与筛选都交由服务端处理，避免只在当前页内搜索。 */
  items(query: { page: number; q: string; status: string }) {
    const params = new URLSearchParams({ page: String(query.page), q: query.q.trim() })
    if (query.status) params.set('status', query.status)
    return adminApi<AdminLibraryPage>(`library/items/?${params}`)
  },
  update(id: string, changes: LibraryEditDraft | { status: CatalogStatus }) {
    return adminApi<AdminLibraryItem>(`library/items/${encodeURIComponent(id)}/`, 'PUT', changes)
  },
  /** 服务端强制先保存为待审核；发布是独立的显式操作。 */
  import(source: LibrarySource, records: unknown[]) {
    return adminApi<LibraryImportResult>('library/import/', 'POST', { source, records })
  },
}
