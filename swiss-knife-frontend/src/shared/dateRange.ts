/** 后台日期范围使用北京时间日历日期，运算在UTC零点进行，避免浏览器时区与夏令时偏移。 */
export type CalendarDay = { value: string; day: number }

export function validDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const date = new Date(`${value}T00:00:00Z`)
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value
}

export function beijingToday(now = new Date()): string {
  const parts = new Intl.DateTimeFormat('en', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(now)
  const part = (name: string) => parts.find((item) => item.type === name)!.value
  return `${part('year')}-${part('month')}-${part('day')}`
}

export function addDays(value: string, offset: number): string {
  if (!validDate(value)) throw new Error('日期无效。')
  const date = new Date(`${value}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + offset)
  return date.toISOString().slice(0, 10)
}

export function shiftMonth(month: string, offset: number): string {
  if (!validDate(`${month}-01`)) throw new Error('月份无效。')
  const date = new Date(`${month}-01T00:00:00Z`)
  date.setUTCMonth(date.getUTCMonth() + offset)
  return date.toISOString().slice(0, 7)
}

/** 每月固定六周，空位不生成可聚焦日期；相邻月份不会出现重复日期按钮。 */
export function calendarWeeks(month: string): (CalendarDay | null)[][] {
  if (!validDate(`${month}-01`)) throw new Error('月份无效。')
  const first = new Date(`${month}-01T00:00:00Z`)
  const leading = (first.getUTCDay() + 6) % 7
  const last = new Date(first)
  last.setUTCMonth(last.getUTCMonth() + 1)
  last.setUTCDate(0)
  const cells = Array.from({ length: 42 }, (_, index) => {
    const day = index - leading + 1
    return day > 0 && day <= last.getUTCDate()
      ? { value: `${month}-${String(day).padStart(2, '0')}`, day }
      : null
  })
  return Array.from({ length: 6 }, (_, index) => cells.slice(index * 7, index * 7 + 7))
}

export function orderedRange(first: string, second: string): [string, string] {
  return first <= second ? [first, second] : [second, first]
}

export function rangePreset(
  preset: 'today' | 'week' | 'month' | 'currentMonth',
  now = new Date(),
): [string, string] {
  const today = beijingToday(now)
  if (preset === 'today') return [today, today]
  if (preset === 'currentMonth') return [`${today.slice(0, 7)}-01`, today]
  return [addDays(today, preset === 'week' ? -6 : -29), today]
}
