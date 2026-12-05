import type { JobStatus } from '../../domain/types.ts'

export interface HistoryFilters {
  q: string
  status: JobStatus | ''
  created_from: string
  created_to: string
}

/** Keep the user-facing filter vocabulary aligned with the personal jobs API. */
export function historyListQuery(page: number, filters: HistoryFilters) {
  const query = new URLSearchParams({ page: String(page) })
  const q = filters.q.trim()
  if (q) query.set('q', q)
  if (filters.status) query.set('status', filters.status)
  if (filters.created_from) query.set('created_from', filters.created_from)
  if (filters.created_to) query.set('created_to', filters.created_to)
  return query.toString()
}

/** Keep pagination totals numeric even when older or malformed responses contain text. */
export function normalizeHistoryTotal(total: unknown, fallback: number) {
  const value = Number(total)
  return Number.isFinite(value) ? Math.max(0, value) : fallback
}

/** If deletions leave the current requested page empty, return its nearest valid predecessor. */
export function previousHistoryPage(page: number, total: number, pageSize: number) {
  const lastPage = Math.max(1, Math.ceil(total / pageSize))
  return Math.min(page - 1, lastPage)
}
