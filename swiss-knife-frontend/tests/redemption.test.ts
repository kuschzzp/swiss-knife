import assert from 'node:assert/strict'
import test from 'node:test'
import { beijingInput, deliveryCsv, expiryIso } from '../src/features/redemption/format.ts'

test('redemption deadline uses Beijing time independently of local timezone', () => {
  assert.equal(expiryIso('2026-12-12 00:00:00'), '2026-12-11T16:00:00.000Z')
  assert.equal(beijingInput(new Date('2026-12-11T16:00:00.000Z')), '2026-12-12 00:00:00')
  assert.equal(expiryIso('2026-02-30 12:00:00'), null)
  assert.equal(expiryIso(''), null)
})

test('delivery CSV quotes fields and prevents formula injection in batch notes', () => {
  const csv = deliveryCsv({
    batch: {
      id: 'batch',
      note: '=HYPERLINK("https://invalid")',
      amount: 100,
      count: 1,
      expires_at: '2026-12-11T16:00:00Z',
      created_at: '2026-12-05T00:00:00Z',
    },
    codes: [{ id: 'code', code: 'ABCD-EFGH', amount: 100, expires_at: '2026-12-11T16:00:00Z' }],
  })
  assert.ok(csv.startsWith('\uFEFF'))
  assert.ok(csv.includes('"2026-12-12 00:00:00"'))
  assert.ok(csv.includes('"\'=HYPERLINK(""https://invalid"")"'))
})
