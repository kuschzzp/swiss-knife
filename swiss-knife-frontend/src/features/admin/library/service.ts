/** 管理端灵感 API：路由拼接集中在此，不让组件直接处理 HTTP 方法。 */
import { adminApi } from '../service'
import type {
  AdminLibraryItem,
  AdminLibraryPage,
  CatalogStatus,
  MaterialSource,
  SourceDraft,
  SourceSyncResult,
} from './types'

export const adminLibraryService = {
  /** 分页与筛选都交由服务端处理，避免只在当前页内搜索。 */
  items(query: { page: number; q: string; status: string; source?: string }) {
    const params = new URLSearchParams({ page: String(query.page), q: query.q.trim() })
    if (query.status) params.set('status', query.status)
    if (query.source) params.set('source', query.source)
    return adminApi<AdminLibraryPage>(`library/items/?${params}`)
  },
  sources: () => adminApi<{ items: MaterialSource[] }>('library/sources/'),
  saveSource(id: string | null, draft: SourceDraft) {
    return adminApi<MaterialSource>(
      id ? `library/sources/${encodeURIComponent(id)}/` : 'library/sources/',
      id ? 'PUT' : 'POST',
      draft,
    )
  },
  // 单源传输总预算45秒，客户端额外预留解析和数据库提交时间。
  syncSource: (id: string) =>
    adminApi<SourceSyncResult>(
      `library/sources/${encodeURIComponent(id)}/sync/`,
      'POST',
      {},
      60_000,
    ),
  deleteSource: (id: string) => adminApi(`library/sources/${encodeURIComponent(id)}/`, 'DELETE'),
  update(id: string, changes: { status: CatalogStatus }) {
    return adminApi<AdminLibraryItem>(`library/items/${encodeURIComponent(id)}/`, 'PUT', changes)
  },
}
