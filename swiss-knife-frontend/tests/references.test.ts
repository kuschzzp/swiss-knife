/** 参考图、遮罩图和标记图的全站输入边界。 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  MAX_REFERENCES,
  MAX_REFERENCE_BYTES,
  MAX_REFERENCES_BYTES,
  validateMaskMarkup,
  validateReferences,
} from '../src/features/generation/references.ts'
import type { DraftReference } from '../src/domain/types.ts'

const reference = (size: number, type = 'image/png') =>
  ({ file: { size, type } }) as unknown as DraftReference

test('sixteen references are accepted and the seventeenth is rejected', () => {
  assert.equal(
    validateReferences(Array.from({ length: MAX_REFERENCES }, () => reference(1024))),
    '',
  )
  assert.match(
    validateReferences(Array.from({ length: MAX_REFERENCES + 1 }, () => reference(1024))),
    /最多添加 16 张/,
  )
})

test('each reference is limited to 50 MB and supported image formats', () => {
  assert.match(validateReferences([reference(MAX_REFERENCE_BYTES + 1)]), /50 MB/)
  assert.equal(validateReferences([reference(MAX_REFERENCE_BYTES)]), '')
  assert.match(validateReferences([reference(1024, 'image/gif')]), /PNG、JPEG 或 WebP/)
  assert.match(validateReferences([reference(0)]), /50 MB/)
})

test('the combined reference size cannot exceed 100 MB', () => {
  const each = Math.floor(MAX_REFERENCES_BYTES / 3) + 1
  assert.match(validateReferences([reference(each), reference(each), reference(each)]), /100 MB/)
})

test('mask and markup are mutually exclusive PNG files with separate size limits', () => {
  const mask = { type: 'image/png', size: 1024 } as File
  const markup = { type: 'image/png', size: 2048 } as File
  assert.equal(validateMaskMarkup(mask, null), '')
  assert.equal(validateMaskMarkup(null, markup), '')
  assert.match(validateMaskMarkup(mask, markup), /不能同时使用/)
  assert.match(validateMaskMarkup({ type: 'image/jpeg', size: 1024 } as File, null), /PNG/)
  assert.match(
    validateMaskMarkup({ type: 'image/png', size: 4 * 1024 * 1024 + 1 } as File, null),
    /4 MB/,
  )
  assert.match(validateMaskMarkup(null, { type: 'image/jpeg', size: 1024 } as File), /PNG/)
  assert.match(
    validateMaskMarkup(null, { type: 'image/png', size: 20 * 1024 * 1024 + 1 } as File),
    /20 MB/,
  )
})
