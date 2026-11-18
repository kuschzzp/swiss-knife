import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  available,
  countLimit,
  normalizeOptions,
  ratio,
  selectOption,
  referenceLimit,
} from '../src/domain/generation.ts'
import type { DrawingOptions, Model } from '../src/domain/types.ts'

const model: Model = {
  id: 1,
  name: 'shared model',
  sizes: ['1024x1024', '2048x2048', '1536x1024'],
  max_images: 4,
  supports_reference: true,
  quality_options: ['low', 'high'],
  background_options: ['opaque', 'transparent'],
  variants: [
    {
      sizes: ['1024x1024', '2048x2048'],
      max_images: 4,
      supports_reference: false,
      quality_options: ['low'],
      background_options: ['transparent'],
    },
    {
      sizes: ['1536x1024'],
      max_images: 1,
      supports_reference: true,
      quality_options: ['high'],
      background_options: ['opaque'],
    },
  ],
}
const options: DrawingOptions = {
  model: '1',
  size: '2048x2048',
  count: 2,
  quality: 'low',
  background: 'transparent',
}

test('combinations require one channel to satisfy every option', () => {
  assert.equal(available(model, options, false), true)
  assert.equal(available(model, { ...options, quality: 'high' }, false), false)
  assert.equal(available(model, options, true), false)
  assert.equal(available(model, { ...options, count: 1.5 }, false), false)
})
test('reference upload selects a coherent variant and resets incompatible parameters', () => {
  const normalized = normalizeOptions(model, options, true)
  assert.deepEqual(normalized, {
    model: '1',
    size: '1536x1024',
    count: 1,
    quality: 'auto',
    background: 'auto',
  })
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

test('selecting a ratio switches the complete channel combination instead of locking controls', () => {
  const next = selectOption(model, options, false, 'size', '1536x1024')!
  assert.deepEqual(next, {
    ...options,
    size: '1536x1024',
    count: 1,
    quality: 'auto',
    background: 'auto',
  })
  assert.equal(available(model, next, false), true)
  assert.deepEqual(options, {
    model: '1',
    size: '2048x2048',
    count: 2,
    quality: 'low',
    background: 'transparent',
  })
})

test('quality and background can switch channels while retaining the explicitly chosen value', () => {
  for (const [field, value] of [
    ['quality', 'high'],
    ['background', 'opaque'],
  ] as const) {
    const next = selectOption(model, options, false, field, value)!
    assert.equal(next[field], value)
    assert.equal(next.size, '1536x1024')
    assert.equal(next.count, 1)
    assert.equal(available(model, next, false), true)
  }
})

test('count selection can leave a one-image channel and never silently clamps the chosen count', () => {
  const wide = {
    ...options,
    size: '1536x1024',
    count: 1,
    quality: 'high',
    background: 'opaque',
  } as DrawingOptions
  const next = selectOption(model, wide, false, 'count', 4)!
  assert.equal(next.count, 4)
  assert.equal(next.size, '1024x1024')
  assert.equal(available(model, next, false), true)
  for (const count of [0, -1, 1.5, NaN, 5, 11]) {
    assert.equal(selectOption(model, wide, false, 'count', count), null)
  }
  assert.equal(selectOption(model, wide, false, 'count', 2, 1), null)
})

test('reference restrictions and unconfigured options stay enforced during reconciliation', () => {
  assert.equal(selectOption(model, options, true, 'background', 'transparent'), null)
  assert.equal(selectOption(model, options, true, 'size', '2048x2048'), null)
  assert.equal(selectOption(model, options, false, 'quality', 'medium'), null)
  assert.equal(selectOption(model, options, false, 'size', '864x1536'), null)
  assert.equal(selectOption(undefined, options, false, 'quality', 'auto'), null)
})

test('invalid custom count can recover through another setting and zero quota only blocks count/submit', () => {
  const next = selectOption(model, { ...options, count: 0 }, false, 'quality', 'low')!
  assert.equal(next.count, 1)
  assert.equal(available(model, next, false), true)
  assert.equal(selectOption(model, options, false, 'count', 1, 0), null)
  const noQuota = selectOption(model, options, false, 'size', '1536x1024', 0)!
  assert.equal(noQuota.size, '1536x1024')
  assert.equal(countLimit(model, noQuota, false, 0), 0)
})

test('model switching preserves supported choices and selects the variant needing fewest changes', () => {
  const switched = { ...model, id: 2, variants: [...model.variants!].reverse() }
  assert.deepEqual(normalizeOptions(switched, { ...options, model: '2' }, false), {
    ...options,
    model: '2',
  })
  const stale = { ...options, model: '2', size: '960x1280' }
  const next = normalizeOptions(switched, stale, false)
  assert.deepEqual(next, { ...stale, size: '1024x1024' })
  const chosen = selectOption(switched, options, false, 'quality', 'auto')!
  assert.equal(chosen.size, options.size)
  assert.equal(chosen.background, options.background)
})

test('legacy extreme ratios normalize safely without making their UI options selectable again', () => {
  const legacy = {
    ...model,
    variants: [{ ...model.variants![0]!, sizes: ['640x1920', '1920x640', '1024x1024', 'auto'] }],
  }
  for (const size of ['640x1920', '1920x640']) {
    const stale = { ...options, size }
    assert.equal(available(legacy, stale, false), false)
    assert.equal(normalizeOptions(legacy, stale, false).size, 'auto')
    assert.equal(selectOption(legacy, options, false, 'size', size), null)
  }
})

test('reference counts use one complete channel and legacy boolean calls still mean one image', () => {
  const multi: Model = {
    ...model,
    max_references: 8,
    variants: [
      { ...model.variants![0]!, supports_reference: true, max_references: 1 },
      { ...model.variants![1]!, max_references: 8 },
    ],
  }
  assert.equal(referenceLimit(multi), 8)
  assert.equal(referenceLimit(model), 1)
  assert.equal(referenceLimit(undefined), 0)
  assert.equal(available(multi, options, true), true)
  assert.equal(available(multi, options, 1), true)
  assert.equal(available(multi, options, 2), false)
  const normalized = normalizeOptions(multi, options, 2)
  assert.equal(normalized.size, '1536x1024')
  assert.equal(normalized.count, 1)
  assert.equal(available(multi, normalized, 8), true)
  assert.equal(countLimit(multi, normalized, 8), 1)
  assert.equal(selectOption(multi, normalized, 8, 'count', 2), null)
  assert.equal(selectOption(multi, normalized, 8, 'size', '2048x2048'), null)
  for (const count of [-1, 0.5, NaN, 9]) {
    assert.equal(available(multi, normalized, count), false)
    assert.equal(selectOption(multi, normalized, count, 'quality', 'auto'), null)
  }
  assert.equal(available(model, normalizeOptions(model, options, true), 2), false)
  assert.equal(referenceLimit({ ...multi, variants: undefined, supports_reference: false }), 0)
})
