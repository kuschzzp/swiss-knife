/**
 * 不依赖界面的公共表示函数：任务状态、上海时区时间、图片尺寸与请求UUID。
 */
import type { Job, JobStatus } from '../domain/types.ts'
import { imageRatio } from '../domain/imageSizes.ts'

// 保留旧导入名，历史调用同样输出全站统一的完整时间格式。
export { formatDateTime, formatDateTime as formatDate } from './dateTime.ts'

export const pending = (job: Job) => job.status === 'queued' || job.status === 'running'

export const statusLabels: Record<JobStatus, string> = {
  queued: '排队中',
  running: '生成中',
  succeeded: '已完成',
  failed: '生成失败',
  uncertain: '生成失败',
}

/** 历史 uncertain 仅用于兼容响应，不再作为独立筛选项。 */
export const statusFilterOptions: { value: JobStatus | ''; label: string }[] = [
  { value: '', label: '全部状态' },
  ...(['queued', 'running', 'succeeded', 'failed'] as const).map((value) => ({
    value,
    label: statusLabels[value],
  })),
]

export function formatSize(value: string) {
  if (value === 'auto') return '自动'
  const match = /^([1-9]\d*)x([1-9]\d*)$/.exec(value)
  if (!match) return value
  const width = Number(match[1])
  const height = Number(match[2])
  return `${imageRatio(value)} · ${width} × ${height}`
}

export function requestId() {
  // 普通HTTP测试环境可能缺少 randomUUID；保留相同的UUIDv4版本位与变体位。
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 15) | 64
  bytes[8] = (bytes[8] & 63) | 128
  const hex = [...bytes].map((value) => value.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}
