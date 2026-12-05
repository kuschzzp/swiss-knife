import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  historyListQuery,
  normalizeHistoryTotal,
  previousHistoryPage,
} from '../src/features/generation/historyList.ts'
import { statusFilterOptions, statusLabels } from '../src/shared/formatters.ts'

test('shared status filters show one failure choice while retaining legacy response labels', () => {
  assert.deepEqual(
    statusFilterOptions.map(({ value }) => value),
    ['', 'queued', 'running', 'succeeded', 'failed'],
  )
  assert.equal(
    new Set(statusFilterOptions.map(({ label }) => label)).size,
    statusFilterOptions.length,
  )
  assert.equal(statusLabels.uncertain, statusLabels.failed)
})

test('history filters map to personal jobs query parameters and omit empty values', () => {
  const query = new URLSearchParams(
    historyListQuery(3, {
      q: '  glass vase  ',
      status: 'failed',
      created_from: '2026-12-01',
      created_to: '',
    }),
  )
  assert.equal(query.get('page'), '3')
  assert.equal(query.get('q'), 'glass vase')
  assert.equal(query.get('status'), 'failed')
  assert.equal(query.get('created_from'), '2026-12-01')
  assert.equal(query.has('created_to'), false)
})

test('history totals normalize numeric API values and use a safe fallback', () => {
  assert.equal(normalizeHistoryTotal(12, 3), 12)
  assert.equal(normalizeHistoryTotal('12', 3), 12)
  assert.equal(normalizeHistoryTotal('invalid', 3), 3)
  assert.equal(normalizeHistoryTotal(-2, 3), 0)
})

test('history pagination returns the nearest valid previous page after deletion', () => {
  assert.equal(previousHistoryPage(3, 25, 24), 2)
  assert.equal(previousHistoryPage(2, 24, 24), 1)
  assert.equal(previousHistoryPage(1, 0, 24), 0)
})
