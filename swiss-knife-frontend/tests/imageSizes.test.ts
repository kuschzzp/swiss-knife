import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  COMMON_IMAGE_SIZES,
  MAX_MODEL_IMAGE_SIZES,
  appendCommonImageSizes,
  canSuggestCommonImageSizes,
  imageRatio,
  imageRatioChoices,
  defaultImageSize,
  suggestedImageSizeProfile,
} from '../src/domain/imageSizes.ts'
import { available } from '../src/domain/generation.ts'
import { formatDateTime, formatSize } from '../src/shared/formatters.ts'
import type { DrawingOptions, Model } from '../src/domain/types.ts'

test('every suggested size satisfies GPT Image 2 custom-size limits and its advertised ratio', () => {
  assert.equal(COMMON_IMAGE_SIZES.length, 10)
  assert.equal(new Set(COMMON_IMAGE_SIZES.map((preset) => preset.ratio)).size, 10)
  for (const preset of COMMON_IMAGE_SIZES) {
    const [width, height] = preset.size.split('x').map(Number)
    const [ratioWidth, ratioHeight] = preset.ratio.split(':').map(Number)
    assert.equal(width % 16, 0, preset.size)
    assert.equal(height % 16, 0, preset.size)
    assert.ok(Math.max(width, height) <= 3840, preset.size)
    assert.ok(width * height >= 655360 && width * height <= 8294400, preset.size)
    assert.ok(width / height >= 1 / 3 && width / height <= 3, preset.size)
    assert.equal(width * ratioHeight, height * ratioWidth, preset.ratio)
    assert.equal(imageRatio(preset.size), preset.ratio)
  }
})

test('cinema ratio and pixel labels stay consistent across resolutions and custom sizes', () => {
  assert.equal(imageRatio('1792x768'), '21:9')
  assert.equal(imageRatio('2688x1152'), '21:9')
  assert.equal(formatSize('1792x768'), '21:9 · 1792 × 768')
  assert.equal(formatSize('1536x864'), '16:9 · 1536 × 864')
  assert.equal(imageRatio('1600x1000'), '8:5')
  assert.equal(imageRatio('auto'), 'auto')
  assert.equal(formatSize('0x0'), '0x0')
  assert.equal(formatDateTime('2026-12-04T14:52:06.123Z'), '2026-12-04 22:52:06')
})

test('every common ratio has a fixed selectable size regardless of configured model sizes', () => {
  const configured = ['1024x1024', '2048x2048', '1600x1000', 'auto']
  const choices = imageRatioChoices(configured)
  assert.deepEqual(choices.find((item) => item.value === '1:1')?.sizes, ['1024x1024', '2048x2048'])
  assert.deepEqual(choices.find((item) => item.value === '16:9')?.sizes, ['1536x864'])
  assert.deepEqual(choices.find((item) => item.value === '8:5')?.sizes, ['1600x1000'])
  assert.deepEqual(choices.find((item) => item.value === 'auto')?.sizes, ['auto'])
  assert.ok(imageRatioChoices([]).every((item) => item.sizes.length > 0))
  assert.deepEqual(configured, ['1024x1024', '2048x2048', '1600x1000', 'auto'])
})

test('suggestions are explicit, preserve saved sizes, and never infer flexible sizes for unknown models', () => {
  const current = ['auto', '2048x2048', '1024x1024']
  for (const id of ['gpt-image-2', 'gpt-image-2.5', 'gpt-image-2.6-flare']) {
    assert.equal(canSuggestCommonImageSizes(id), true)
    const draft = appendCommonImageSizes(id, current)
    assert.deepEqual(draft.sizes.slice(0, current.length), current)
    assert.equal(new Set(draft.sizes).size, draft.sizes.length)
    assert.equal(draft.added, 9)
    assert.equal(draft.skipped, 0)
  }
  for (const id of ['unknown-image-model', 'gpt-image-1', 'gpt-image-20', 'gpt-image-2.60']) {
    assert.equal(canSuggestCommonImageSizes(id), false)
    assert.deepEqual(appendCommonImageSizes(id, current), { sizes: current, added: 0, skipped: 0 })
  }
  assert.deepEqual(current, ['auto', '2048x2048', '1024x1024'])
})

test('appending stops at the backend limit and repeated actions never duplicate a preset', () => {
  const current = Array.from({ length: 19 }, (_, index) => `${1600 + index * 16}x1024`)
  const draft = appendCommonImageSizes('gpt-image-2.6-flare', current)
  assert.equal(draft.sizes.length, MAX_MODEL_IMAGE_SIZES)
  assert.equal(draft.added, 1)
  assert.equal(draft.skipped, 10)
  assert.deepEqual(draft.sizes.slice(0, current.length), current)
  const repeated = appendCommonImageSizes('gpt-image-2.6-flare', draft.sizes)
  assert.deepEqual(repeated.sizes, draft.sizes)
  assert.equal(repeated.added, 0)
  const complete = appendCommonImageSizes('gpt-image-2', ['auto'])
  assert.deepEqual(appendCommonImageSizes('gpt-image-2', complete.sizes).sizes, complete.sizes)
})

test('common ratios and quantities stay available while actual reference limits remain enforced', () => {
  const model: Model = {
    id: 1,
    name: 'shared',
    sizes: ['1024x1024', '1536x864'],
    max_images: 4,
    supports_reference: true,
    quality_options: [],
    background_options: [],
    variants: [
      {
        sizes: ['1024x1024'],
        max_images: 4,
        supports_reference: true,
        quality_options: [],
        background_options: [],
      },
      {
        sizes: ['1536x864'],
        max_images: 1,
        supports_reference: false,
        quality_options: [],
        background_options: [],
      },
    ],
  }
  const values: DrawingOptions = {
    model: '1',
    size: '1024x1024',
    count: 1,
    quality: 'auto',
    background: 'auto',
    output_format: 'png',
    output_compression: null,
    complexity: null,
    moderation: 'auto',
    input_fidelity: null,
  }
  const wide = imageRatioChoices(model.sizes).find((item) => item.value === '16:9')!
  assert.ok(wide.sizes.some((size) => available(model, { ...values, size }, false)))
  assert.ok(wide.sizes.every((size) => !available(model, { ...values, size }, 2)))
  assert.ok(wide.sizes.every((size) => available(model, { ...values, size, count: 2 }, false)))
  assert.equal(available(model, { ...values, size: '1792x768' }, false), true)
})

test('retired extreme ratios stay hidden even when legacy configuration contains them', () => {
  const configured = ['640x1920', '1920x640', '1024x3072', '3072x1024', '1024x1024', 'auto']
  const choices = imageRatioChoices(configured)
  assert.equal(choices.length, 11)
  assert.ok(choices.every((item) => !['1:3', '3:1'].includes(item.value)))
  assert.deepEqual(
    choices.flatMap((item) => item.sizes).sort(),
    ['auto', ...COMMON_IMAGE_SIZES.map((item) => item.size)].sort(),
  )
  assert.equal(defaultImageSize(), 'auto')
  // 历史配方和结果的尺寸标签仍可正常解析。
  assert.equal(imageRatio('640x1920'), '1:3')
  assert.equal(imageRatio('1920x640'), '3:1')
})

test('known GPT variants share the same explicit configuration profile including auto', () => {
  const expected = ['auto', ...COMMON_IMAGE_SIZES.map((item) => item.size)]
  for (const id of [
    'gpt-image-2.5-flare',
    'gpt-image-2.5-sunburst-2026-09-08',
    'gpt-image-2.6-flare',
    'gpt-image-2.6-sunburst',
  ]) {
    assert.deepEqual(suggestedImageSizeProfile(id), expected)
    assert.deepEqual(appendCommonImageSizes(id, []).sizes, expected)
  }
  assert.equal(suggestedImageSizeProfile('gpt-image-2.7-flare'), null)
  assert.equal(suggestedImageSizeProfile('unknown-image-model'), null)
})
