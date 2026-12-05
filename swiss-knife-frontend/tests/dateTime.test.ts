import { test } from 'node:test'
import assert from 'node:assert/strict'
import { formatDateTime, parseDateTime } from '../src/shared/dateTime.ts'
import { formatDate } from '../src/shared/formatters.ts'

test('时间点统一转换为北京时间并保留年份和秒，忽略毫秒', () => {
  assert.equal(formatDateTime('2026-12-04T14:52:06.123Z'), '2026-12-04 22:52:06')
  assert.equal(formatDateTime('2026-12-04T22:52:06+08:00'), '2026-12-04 22:52:06')
  assert.equal(formatDateTime('2026-12-04T06:52:06-08:00'), '2026-12-04 22:52:06')
})

test('北京时间跨年与午夜补零，不输出 24 点', () => {
  assert.equal(formatDateTime('2026-12-31T16:00:00Z'), '2027-01-01 00:00:00')
  assert.equal(formatDateTime('2026-01-01T17:02:03Z'), '2026-01-02 01:02:03')
  assert.equal(formatDateTime('2024-02-29T15:59:59Z'), '2024-02-29 23:59:59')
  assert.equal(formatDateTime('2024-02-29T16:00:00Z'), '2024-03-01 00:00:00')
})

test('支持 Date 与毫秒时间戳，时间戳 0 不被当作空值', () => {
  const date = new Date('2026-12-04T14:52:06Z')
  assert.equal(formatDateTime(date), '2026-12-04 22:52:06')
  assert.equal(formatDateTime(date.getTime()), '2026-12-04 22:52:06')
  assert.equal(formatDateTime(0), '1970-01-01 08:00:00')
  assert.equal(date.toISOString(), '2026-12-04T14:52:06.000Z')
})

test('空值和无效值返回占位文案，不抛错或生成无效 datetime', () => {
  for (const value of [null, undefined, '', '  ', 'not-a-date', NaN, Infinity, new Date(NaN)]) {
    assert.equal(parseDateTime(value), null)
    assert.equal(formatDateTime(value), '—')
    assert.equal(formatDateTime(value, '尚未同步'), '尚未同步')
  }
  assert.equal(
    parseDateTime('2026-12-04T22:52:06+08:00')?.toISOString(),
    '2026-12-04T14:52:06.000Z',
  )
})

test('旧 formatDate 导入同样输出完整格式，避免新旧界面混用', () => {
  assert.equal(formatDate('2026-12-04T14:52:06Z'), '2026-12-04 22:52:06')
  assert.equal(formatDate(null), '—')
})
