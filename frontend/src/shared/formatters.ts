import type { Job, JobStatus } from '../domain/types'

export const pending = (job: Job) => job.status === 'queued' || job.status === 'running'

export const statusLabels: Record<JobStatus, string> = {
  queued: '排队中',
  running: '生成中',
  succeeded: '已完成',
  failed: '生成失败',
  uncertain: '结果待确认',
}

export function formatDate(value: string) {
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Shanghai',
  }).format(new Date(value))
}

export function formatSize(value: string) {
  if (value === 'auto') return '自动'
  const match = /^(\d+)x(\d+)$/.exec(value)
  if (!match) return value
  const width = Number(match[1])
  const height = Number(match[2])
  function divisor(a: number, b: number): number {
    return b === 0 ? a : divisor(b, a % b)
  }
  const common = divisor(width, height)
  return common ? `${width / common}:${height / common} · ${width} × ${height}` : value
}

export function requestId() {
  // randomUUID is unavailable on plain HTTP, which is useful for private test deployments.
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 15) | 64
  bytes[8] = (bytes[8] & 63) | 128
  const hex = [...bytes].map(value => value.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}
