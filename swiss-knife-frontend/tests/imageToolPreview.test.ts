/** 单画布预览状态：结果默认显示，失效后回到原图，源切换后恢复适配。 */
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { effectScope, ref } from 'vue'
import { useImageToolPreview } from '../src/features/tools/useImageToolPreview.ts'

test('starts on the original and switches to the result when processing completes', () => {
  const scope = effectScope()
  const originalUrl = ref('blob:original')
  const resultUrl = ref('')
  const preview = scope.run(() => useImageToolPreview(originalUrl, resultUrl))!
  try {
    assert.equal(preview.source.value, 'original')
    assert.equal(preview.activeUrl.value, 'blob:original')
    resultUrl.value = 'blob:result'
    assert.equal(preview.source.value, 'result')
    assert.equal(preview.activeUrl.value, 'blob:result')
    assert.equal(preview.hasResult.value, true)
  } finally {
    scope.stop()
  }
})

test('switches to the original when results expire and resets zoom when switching sources', () => {
  const scope = effectScope()
  const originalUrl = ref('blob:original')
  const resultUrl = ref('blob:result')
  const preview = scope.run(() => useImageToolPreview(originalUrl, resultUrl))!
  try {
    assert.equal(preview.source.value, 'result')
    preview.zoom.value = 'actual'
    preview.selectSource('original')
    assert.equal(preview.activeUrl.value, 'blob:original')
    assert.equal(preview.zoom.value, 'fit')
    preview.zoom.value = 'actual'
    resultUrl.value = ''
    assert.equal(preview.source.value, 'original')
    assert.equal(preview.activeUrl.value, 'blob:original')
    assert.equal(preview.hasResult.value, false)
    preview.selectSource('result')
    assert.equal(preview.source.value, 'original')
  } finally {
    scope.stop()
  }
})

test('replacing the source URL restores fit mode', () => {
  const scope = effectScope()
  const originalUrl = ref('blob:original')
  const resultUrl = ref('')
  const preview = scope.run(() => useImageToolPreview(originalUrl, resultUrl))!
  try {
    preview.zoom.value = 'actual'
    originalUrl.value = 'blob:replacement'
    assert.equal(preview.activeUrl.value, 'blob:replacement')
    assert.equal(preview.zoom.value, 'fit')
  } finally {
    scope.stop()
  }
})
