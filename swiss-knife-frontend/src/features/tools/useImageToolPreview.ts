/** 单画布原图/结果预览状态；结果到达后自动切换，结果失效后回到原图。 */
import { computed, ref, watch } from 'vue'
import type { Ref } from 'vue'

export type ImageToolSource = 'original' | 'result'
export type ImageToolZoom = 'fit' | 'actual'

export function useImageToolPreview(
  originalUrl: Readonly<Ref<string>>,
  resultUrl: Readonly<Ref<string>>,
) {
  const source = ref<ImageToolSource>(resultUrl.value ? 'result' : 'original')
  const zoom = ref<ImageToolZoom>('fit')
  const hasResult = computed(() => Boolean(resultUrl.value))
  const activeUrl = computed(() =>
    source.value === 'result' && resultUrl.value ? resultUrl.value : originalUrl.value,
  )

  watch(
    resultUrl,
    (url) => {
      if (url) source.value = 'result'
      else if (source.value === 'result') source.value = 'original'
    },
    { flush: 'sync' },
  )
  watch([originalUrl, resultUrl], () => (zoom.value = 'fit'), { flush: 'sync' })
  watch(source, () => (zoom.value = 'fit'), { flush: 'sync' })

  function selectSource(value: ImageToolSource) {
    if (value === 'result' && !hasResult.value) return
    source.value = value
  }

  return { source, zoom, hasResult, activeUrl, selectSource }
}
