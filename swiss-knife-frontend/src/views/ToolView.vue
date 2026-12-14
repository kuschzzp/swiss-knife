<script setup lang="ts">
import { useErrorToast } from '../shared/useErrorToast'

/** 本地图片工具的状态协调；处理结果仍只属于当前页面。 */
import { computed, onUnmounted, ref, toRef, watch } from 'vue'
import { api } from '../api'
import ImageToolWorkbench from '../features/tools/ImageToolWorkbench.vue'
import type { ImageToolSource, ImageToolZoom } from '../features/tools/useImageToolPreview'
import { useImageToolPreview } from '../features/tools/useImageToolPreview'
import { useObjectUrl } from '../shared/useObjectUrl'
import type { Operation } from '../features/tools/operations'
import { useStudio } from '../studio'

const props = defineProps<{ operation: Operation }>()
const studio = useStudio()
const { ready, requireAccount, handleUnauthorized } = studio
// 文件和倍率跨认证页保留，预览地址和处理结果仍由当前工具页自行创建与释放。
const toolDraft = studio.toolDrafts.forOperation(props.operation)
const original = toRef(toolDraft, 'original')
const processed = ref<Blob | null>(null)
const originalUrl = useObjectUrl(original)
const resultUrl = useObjectUrl(processed)
const preview = useImageToolPreview(originalUrl, resultUrl)
const scale = toRef(toolDraft, 'scale')
const busy = ref(false)
const error = ref('')
const originalSize = ref<{ width: number; height: number } | null>(null)
const processedSize = ref<{ width: number; height: number } | null>(null)
const activeSize = computed(() =>
  preview.source.value === 'result' ? processedSize.value : originalSize.value,
)
const sizeLabel = computed(() =>
  activeSize.value ? `${activeSize.value.width} × ${activeSize.value.height} px` : '',
)
let disposed = false

function clearResult() {
  processed.value = null
  processedSize.value = null
}

function recordImageSize(image: HTMLImageElement) {
  if (image.src !== preview.activeUrl.value) return
  const size = { width: image.naturalWidth, height: image.naturalHeight }
  if (preview.source.value === 'result') processedSize.value = size
  else originalSize.value = size
}

// 即使工具页没有卸载，退出或真实换号也必须立即移除旧账号的处理结果。
watch(() => studio.session.value.user?.username, clearResult, { flush: 'sync' })
watch(original, () => (originalSize.value = null), { flush: 'sync' })

function selectScale(factor: number) {
  if (factor === scale.value) return
  scale.value = factor
  clearResult()
}

function choose(file?: File) {
  if (busy.value || !file) return
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    error.value = '请选择 PNG、JPEG 或 WebP 图片。'
    return
  }
  if (file.size > 12 * 1024 * 1024) {
    error.value = '请选择不超过 12 MB 的图片。'
    return
  }
  clearResult()
  originalSize.value = null
  original.value = file
  error.value = ''
}

async function processImage() {
  if (busy.value || !ready.value || !original.value || !requireAccount()) return
  const version = studio.identityVersion()
  busy.value = true
  error.value = ''
  const form = new FormData()
  form.append('image', original.value)
  if (props.operation === 'upscale') form.append('scale', String(scale.value))
  try {
    const result = await api<Blob>(`tools/${props.operation}/`, form, 'blob')
    if (!disposed && version === studio.identityVersion()) {
      clearResult()
      processed.value = result
    }
  } catch (cause) {
    if (!disposed && version === studio.identityVersion()) {
      handleUnauthorized(cause)
      error.value = (cause as Error).message
    }
  } finally {
    busy.value = false
  }
}

function selectSource(source: ImageToolSource) {
  preview.selectSource(source)
}

function selectZoom(zoom: ImageToolZoom) {
  preview.zoom.value = zoom
}

onUnmounted(() => {
  disposed = true
  clearResult()
})

useErrorToast(error)
</script>

<template>
  <ImageToolWorkbench
    :operation="operation"
    :original="original"
    :original-url="originalUrl"
    :result-url="resultUrl"
    :active-url="preview.activeUrl.value"
    :source="preview.source.value"
    :zoom="preview.zoom.value"
    :has-result="preview.hasResult.value"
    :scale="scale"
    :busy="busy"
    :ready="ready"
    :size-label="sizeLabel"
    @select-file="choose"
    @process="processImage"
    @scale-change="selectScale"
    @source-change="selectSource"
    @zoom-change="selectZoom"
    @image-load="recordImageSize"
  />
</template>
