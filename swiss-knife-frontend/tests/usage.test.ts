/** 上游用量展示兼容常见 token 字段与未知结构。 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { usageSummary } from '../src/domain/usage.ts'

test('common OpenAI and Gemini token fields are summarized in Chinese', () => {
  assert.equal(usageSummary(undefined), '')
  assert.equal(usageSummary({}), '')
  assert.equal(
    usageSummary({ input_tokens: 12, output_tokens: 34, total_tokens: 46 }),
    '用量 输入 12 · 输出 34 · 合计 46',
  )
  assert.equal(
    usageSummary({ promptTokenCount: 8, candidatesTokenCount: 9, totalTokenCount: 17 }),
    '用量 输入 8 · 输出 9 · 合计 17',
  )
})

test('unknown or non-numeric usage never throws and still reports availability', () => {
  assert.equal(usageSummary({ cached: 3, model: 'x' }), '用量 cached 3')
  assert.equal(usageSummary({ note: 'ok' }), '用量已记录')
  assert.equal(usageSummary({ zero: 0 }), '用量 zero 0')
})
