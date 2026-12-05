/** 公共画图设置独立于模型目录；参考图与全站输入边界仍严格校验。 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  available,
  countLimit,
  normalizeOptions,
  selectOption,
  referenceLimit,
  ratio,
  supportsCompression,
  supportsComplexity,
  supportsInputFidelity,
  supportsMask,
  supportsMarkup,
  supportsModeration,
  supportsOutputFormat,
} from '../src/domain/generation.ts'
import type { DrawingOptions, Model } from '../src/domain/types.ts'

const model: Model = {
  id: 1,
  name: 'restricted metadata',
  sizes: ['1024x1024'],
  max_images: 1,
  supports_reference: true,
  max_references: 2,
  quality_options: [],
  background_options: [],
}
const options: DrawingOptions = {
  model: '1',
  size: '1536x864',
  count: 10,
  quality: 'high',
  background: 'transparent',
  output_format: 'png',
  output_compression: null,
  complexity: null,
  moderation: 'auto',
  input_fidelity: null,
}

test('four common settings are available even when model metadata only advertises one square image', () => {
  assert.equal(available(model, options, false), true)
  assert.equal(available(model, { ...options, quality: 'medium', size: 'auto' }, 2), true)
  assert.equal(countLimit(model, options, 2), 10)
})

test('changing one setting preserves every other explicit choice', () => {
  for (const [field, value] of [
    ['size', '960x1280'],
    ['count', 8],
    ['quality', 'low'],
    ['background', 'opaque'],
  ] as const) {
    assert.deepEqual(selectOption(model, options, 2, field, value), { ...options, [field]: value })
  }
  assert.equal(options.count, 10)
  assert.equal(options.size, '1536x864')
})

test('model or reference changes do not normalize valid choices to declared capabilities', () => {
  for (const changed of [
    undefined,
    model,
    { ...model, id: 2, sizes: [], max_images: 1, supports_reference: false },
  ]) {
    assert.deepEqual(normalizeOptions(changed, options, 8, 1), options)
  }
})

test('only global quantity and remaining quota limits restrict quantity choices', () => {
  for (const count of [1, 2, 5, 8, 10])
    assert.equal(selectOption(model, options, false, 'count', count)?.count, count)
  for (const count of [0, -1, 1.5, NaN, Infinity, 11])
    assert.equal(selectOption(model, options, false, 'count', count), null)
  assert.equal(countLimit(model, options, false, 2), 2)
  assert.equal(countLimit(model, options, false, 0), 0)
  assert.equal(selectOption(model, options, false, 'count', 3, 2), null)
  assert.deepEqual(selectOption(model, options, false, 'quality', 'medium', 0), {
    ...options,
    quality: 'medium',
  })
  assert.deepEqual(normalizeOptions(model, options, false, 0), options)
})

test('missing models and unsupported reference counts still block submission', () => {
  assert.equal(available(undefined, options, false), false)
  assert.equal(available(model, options, 2), true)
  for (const references of [-1, 0.5, NaN, 3, 9])
    assert.equal(available(model, options, references), false)
  assert.equal(available({ ...model, supports_reference: false }, options, 1), false)
  assert.equal(referenceLimit(model), 2)
  assert.equal(referenceLimit(undefined), 0)
  // 不支持参考图不应连带禁用质量、背景或比例按钮。
  assert.deepEqual(
    selectOption({ ...model, supports_reference: false }, options, 2, 'size', 'auto'),
    { ...options, size: 'auto' },
  )
})

test('invalid and retired sizes cannot enter a submission through custom input or history', () => {
  for (const size of ['', 'junk', '0x0', '1x-2', '640x1920', '1920x640']) {
    assert.equal(available(model, { ...options, size }, false), false)
    assert.equal(selectOption(model, options, false, 'size', size), null)
    assert.equal(normalizeOptions(model, { ...options, size }, false).size, 'auto')
  }
  assert.equal(ratio('1792x768'), '21:9')
  assert.equal(ratio('auto'), 'auto')
})

test('advanced options require an explicit model capability and compatible format combinations', () => {
  const advanced: Model = {
    ...model,
    output_formats: ['png', 'webp'],
    supports_output_compression: true,
    complexity_options: ['low', 'medium'],
    moderation_options: ['auto', 'low'],
    supports_input_fidelity: true,
    supports_mask: true,
    supports_markup: true,
  }
  const enabled = {
    ...options,
    output_format: 'webp' as const,
    output_compression: 80,
    complexity: 'low' as const,
    moderation: 'low' as const,
    input_fidelity: 'high' as const,
  }
  assert.equal(available(advanced, enabled, false), true)
  assert.equal(available(model, { ...options, output_format: 'webp' }, false), false)
  assert.equal(
    available(
      { ...advanced, supports_output_compression: false },
      {
        ...options,
        output_format: 'webp',
        output_compression: 80,
      },
      false,
    ),
    false,
  )
  assert.equal(available(advanced, { ...options, complexity: 'high' }, false), false)
  assert.equal(available(model, { ...options, moderation: 'low' }, false), false)
  assert.equal(available(model, { ...options, input_fidelity: 'high' }, false), false)
  assert.equal(available(advanced, { ...options, output_format: 'jpeg' }, false), false)

  assert.equal(supportsOutputFormat(advanced, 'webp'), true)
  assert.equal(supportsOutputFormat(model, 'webp'), false)
  assert.equal(supportsCompression(advanced), true)
  assert.equal(supportsComplexity(advanced, 'medium'), true)
  assert.equal(supportsComplexity(model, 'low'), false)
  assert.equal(supportsModeration(advanced, 'low'), true)
  assert.equal(supportsModeration(model, 'low'), false)
  assert.equal(supportsInputFidelity(advanced), true)
  assert.equal(supportsMask(advanced), true)
  assert.equal(supportsMarkup(advanced), true)
})

test('transparent background and compression stay tied to compatible output formats', () => {
  const advanced: Model = {
    ...model,
    output_formats: ['png', 'webp', 'jpeg'],
    supports_output_compression: true,
  }
  assert.equal(available(advanced, { ...options, output_format: 'jpeg' }, false), false)
  assert.equal(
    available(advanced, { ...options, output_format: 'jpeg', background: 'opaque' }, false),
    true,
  )
  assert.equal(
    available(advanced, { ...options, output_format: 'png', output_compression: 50 }, false),
    false,
  )
  assert.equal(
    available(advanced, { ...options, output_format: 'webp', output_compression: 50 }, false),
    true,
  )
})

test('invalid advanced values normalize without resetting valid choices', () => {
  const advanced: Model = {
    ...model,
    output_formats: ['png', 'webp', 'jpeg'],
    supports_output_compression: true,
    complexity_options: ['low', 'medium', 'high'],
    moderation_options: ['auto', 'low'],
    supports_input_fidelity: true,
  }
  const valid = {
    ...options,
    output_format: 'jpeg' as const,
    output_compression: 40,
    complexity: 'medium' as const,
    moderation: 'low' as const,
    input_fidelity: 'low' as const,
  }
  assert.deepEqual(normalizeOptions(advanced, valid, false), valid)
  const invalid = normalizeOptions(
    advanced,
    {
      ...valid,
      output_format: 'gif' as never,
      output_compression: 101,
      complexity: 'max' as never,
      moderation: 'strict' as never,
      input_fidelity: 'auto' as never,
    },
    false,
  )
  assert.equal(invalid.output_format, 'png')
  assert.equal(invalid.output_compression, null)
  assert.equal(invalid.complexity, null)
  assert.equal(invalid.moderation, 'auto')
  assert.equal(invalid.input_fidelity, null)
  assert.equal(invalid.size, valid.size)
  assert.equal(invalid.count, valid.count)
  assert.deepEqual(selectOption(advanced, options, false, 'output_format', 'webp'), {
    ...options,
    output_format: 'webp',
  })
  assert.equal(selectOption(advanced, options, false, 'output_compression', 101), null)
})

test('legacy reference variants are combined only for their actual reference limits', () => {
  const variants = {
    ...model,
    variants: [
      {
        sizes: ['1024x1024'],
        max_images: 1,
        supports_reference: false,
        quality_options: [],
        background_options: [],
      },
      {
        sizes: [],
        max_images: 1,
        supports_reference: true,
        max_references: 8,
        quality_options: [],
        background_options: [],
      },
    ],
  }
  assert.equal(referenceLimit(variants), 8)
  assert.equal(available(variants, options, 8), true)
})
