/** 日期范围跨月、闰年与北京时间边界回归，不依赖浏览器或真实接口。 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  addDays,
  beijingToday,
  calendarWeeks,
  orderedRange,
  rangePreset,
  shiftMonth,
  validDate,
} from '../src/shared/dateRange.ts'

test('北京时间跨日与快捷范围不受本机时区影响，最近7天包含今天', () => {
  const now = new Date('2026-11-18T16:30:00Z')
  assert.equal(beijingToday(now), '2026-11-19')
  assert.deepEqual(rangePreset('today', now), ['2026-11-19', '2026-11-19'])
  assert.deepEqual(rangePreset('week', now), ['2026-11-13', '2026-11-19'])
  assert.deepEqual(rangePreset('month', now), ['2026-10-21', '2026-11-19'])
  assert.deepEqual(rangePreset('currentMonth', now), ['2026-11-01', '2026-11-19'])
})
test('日历覆盖闰日和跨年，不把无效日期归一化为另一天', () => {
  assert.equal(validDate('2024-02-29'), true)
  assert.equal(validDate('2026-02-29'), false)
  assert.equal(validDate('2026-11-31'), false)
  assert.equal(validDate('2026-1-1'), false)
  assert.equal(addDays('2024-03-01', -1), '2024-02-29')
  assert.equal(addDays('2026-12-31', 1), '2027-01-01')
  assert.equal(shiftMonth('2026-12', 1), '2027-01')
  assert.equal(shiftMonth('2026-01', -1), '2025-12')
})
test('月历周一开头且没有跨月重复日期，先选结束日期也能得到有序范围', () => {
  const weeks = calendarWeeks('2026-11')
  assert.equal(weeks.length, 6)
  assert.ok(weeks.every((week) => week.length === 7))
  assert.equal(weeks[0][0], null)
  assert.equal(weeks[0][6]?.value, '2026-11-01')
  const days = weeks.flat().filter((day) => day !== null)
  assert.equal(days.length, 30)
  assert.equal(new Set(days.map((day) => day.value)).size, 30)
  assert.deepEqual(orderedRange('2026-11-19', '2026-11-13'), ['2026-11-13', '2026-11-19'])
  assert.deepEqual(orderedRange('2026-11-19', '2026-11-19'), ['2026-11-19', '2026-11-19'])
})
