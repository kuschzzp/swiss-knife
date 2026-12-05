/** 全站时间点统一以北京时间显示；数字输入为毫秒时间戳，接口字符串使用带时区的 ISO 8601。 */
export type DateTimeValue = string | number | Date | null | undefined
export const DISPLAY_TIME_ZONE = 'Asia/Shanghai'

const dateTimeFormatter = new Intl.DateTimeFormat('en', {
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23',
  timeZone: DISPLAY_TIME_ZONE,
})

export function parseDateTime(value: DateTimeValue): Date | null {
  if (value == null || (typeof value === 'string' && !value.trim())) return null
  const date = value instanceof Date ? value : new Date(value)
  return Number.isFinite(date.getTime()) ? date : null
}

/** 固定 yyyy-MM-dd HH:mm:ss；空值和无效值使用占位文案，不中断页面渲染。 */
export function formatDateTime(value: DateTimeValue, placeholder = '—'): string {
  const date = parseDateTime(value)
  if (!date) return placeholder
  const parts = dateTimeFormatter.formatToParts(date)
  const values = Object.fromEntries(parts.map(({ type, value: part }) => [type, part]))
  return `${values.year}-${values.month}-${values.day} ${values.hour}:${values.minute}:${values.second}`
}
