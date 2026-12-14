import assert from 'node:assert/strict'
import test from 'node:test'
import { eventSummary, quotaLabel, quotaSegments } from '../src/features/admin/quota.ts'
import type { AdminEvent } from '../src/features/admin/types.ts'

test('quota meter handles zero and lowered limits without hiding real occupancy', () => {
  assert.deepEqual(quotaSegments(0, 5, 3), { used: 0, reserved: 0 })
  assert.deepEqual(quotaSegments(100, 70, 50), { used: 70, reserved: 30 })
  assert.deepEqual(quotaSegments(10, 20, 2), { used: 100, reserved: 0 })
})
test('quota history distinguishes a zero limit from following the default', () => {
  assert.equal(quotaLabel(0), '0 张 / 日')
  assert.equal(quotaLabel(null), '跟随默认')
  const event = {
    action: 'quota.update',
    before: { daily_limit: 0 },
    after: { daily_limit: null },
  } as AdminEvent
  assert.equal(eventSummary(event), '0 张 / 日 → 跟随默认')
})
