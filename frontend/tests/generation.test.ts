import { test } from 'node:test'
import assert from 'node:assert/strict'
import { available, countLimit, normalizeOptions, ratio } from '../src/domain/generation.ts'
import type { DrawingOptions, Model } from '../src/domain/types.ts'

const model: Model = {
  id: 1, name: 'shared model', sizes: ['1024x1024', '2048x2048', '1536x1024'], max_images: 4,
  supports_reference: true, quality_options: ['low', 'high'], background_options: ['opaque', 'transparent'],
  variants: [
    { sizes: ['1024x1024', '2048x2048'], max_images: 4, supports_reference: false, quality_options: ['low'], background_options: ['transparent'] },
    { sizes: ['1536x1024'], max_images: 1, supports_reference: true, quality_options: ['high'], background_options: ['opaque'] },
  ],
}
const options: DrawingOptions = { model: '1', size: '2048x2048', count: 2, quality: 'low', background: 'transparent' }

test('combinations require one channel to satisfy every option', () => {
  assert.equal(available(model, options, false), true)
  assert.equal(available(model, { ...options, quality: 'high' }, false), false)
  assert.equal(available(model, options, true), false)
  assert.equal(available(model, { ...options, count: 1.5 }, false), false)
})
test('reference upload selects a coherent variant and resets incompatible parameters', () => {
  const normalized = normalizeOptions(model, options, true)
  assert.deepEqual(normalized, { model: '1', size: '1536x1024', count: 1, quality: 'auto', background: 'auto' })
  assert.equal(available(model, normalized, true), true)
})
test('valid high resolution survives normalization and quota limits apply', () => {
  assert.deepEqual(normalizeOptions(model, options, false), options)
  assert.equal(countLimit(model, options, false, 1), 1)
  assert.equal(countLimit(model, options, false, 0), 0)
  assert.equal(normalizeOptions(model, options, false, 1).count, 1)
  assert.equal(ratio('2048x2048'), '1:1')
  assert.equal(ratio('auto'), 'auto')
})
test('missing models and reference-incompatible models remain unavailable', () => {
  assert.equal(available(undefined, options, false), false)
  assert.equal(countLimit(undefined, options, false), 0)
  const noReference = { ...model, variants: model.variants!.slice(0, 1) }
  assert.equal(available(noReference, normalizeOptions(noReference, options, true), true), false)
})
