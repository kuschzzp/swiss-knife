/** 私人素材用例：文件选择、预览回收、上传、分类及删除确认状态。 */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { libraryService } from './service.ts'
import type { AssetKind, AssetPage, LibraryAsset } from './types'

export interface AssetUpload {
  id: string
  file: File
  preview: string
  name: string
  status: 'pending' | 'uploading' | 'done' | 'error' | 'invalid'
  error: string
}

/** 面板以用户名作为 key；卸载后不允许旧账号请求继续写入显示状态。 */
export function useAssets(onError: (cause: unknown) => void) {
  const data = ref<AssetPage | null>(null)
  const loading = ref(false),
    uploading = ref(false),
    error = ref(''),
    success = ref('')
  const queue = ref<AssetUpload[]>([])
  const kind = ref<AssetKind>('other'),
    filter = ref(''),
    query = ref('')
  const selectedDelete = ref<LibraryAsset | null>(null),
    deleting = ref(false),
    deleteError = ref('')
  let live = true
  let version = 0
  const shown = computed(
    () =>
      data.value?.items.filter(
        (asset) =>
          (!filter.value || asset.kind === filter.value) &&
          asset.name.toLocaleLowerCase().includes(query.value.trim().toLocaleLowerCase()),
      ) || [],
  )
  const uploadAvailable = computed(
    () =>
      !!data.value &&
      data.value.usage.count < data.value.usage.max_count &&
      data.value.usage.bytes < data.value.usage.max_bytes,
  )
  const pending = computed(() =>
    queue.value.filter((item) => item.status === 'pending' || item.status === 'error'),
  )
  const completed = computed(() => queue.value.filter((item) => item.status === 'done').length)

  function fail(cause: unknown) {
    error.value = cause instanceof Error ? cause.message : '操作未完成，请重试。'
    onError(cause)
  }

  /** 刷新和上传完成后的重载可能交错，仅最新请求可以更新列表。 */
  async function load() {
    if (uploading.value) return
    const request = ++version
    loading.value = true
    error.value = ''
    try {
      const next = await libraryService.assets()
      if (live && request === version) data.value = next
    } catch (cause) {
      if (live && request === version) fail(cause)
    } finally {
      if (live && request === version) loading.value = false
    }
  }

  function removeQueued(id: string) {
    if (uploading.value) return
    const item = queue.value.find((item) => item.id === id)
    if (item?.preview) URL.revokeObjectURL(item.preview)
    queue.value = queue.value.filter((item) => item.id !== id)
  }
  function clearQueue() {
    for (const item of queue.value) if (item.preview) URL.revokeObjectURL(item.preview)
    queue.value = []
  }
  /** 非法文件留在队列中解释原因；后端仍校验真实图片及持久化后的容量。 */
  function chooseFile(event: Event) {
    const input = event.target as HTMLInputElement
    const files = Array.from(input.files || [])
    input.value = ''
    if (uploading.value) return
    const limit = Math.max(0, (data.value?.usage.max_count ?? 100) - queue.value.length)
    if (files.length > limit) error.value = `本次最多可添加 ${limit} 张图片，请分批选择。`
    for (const next of files.slice(0, limit)) {
      if (
        queue.value.some(
          (item) =>
            item.file.name === next.name &&
            item.file.size === next.size &&
            item.file.lastModified === next.lastModified,
        )
      )
        continue
      const valid =
        ['image/png', 'image/jpeg', 'image/webp'].includes(next.type) &&
        next.size > 0 &&
        next.size <= 10 * 1024 * 1024
      queue.value.push({
        id: crypto.randomUUID(),
        file: next,
        name: next.name.replace(/\.[^.]+$/, '').slice(0, 100),
        preview: valid ? URL.createObjectURL(next) : '',
        status: valid ? 'pending' : 'invalid',
        error: valid ? '' : '请选择 10 MB 以内的 PNG、JPEG 或 WebP 图片。',
      })
    }
    success.value = ''
  }

  async function upload() {
    if (uploading.value || loading.value || deleting.value || !pending.value.length) return
    error.value = ''
    success.value = ''
    uploading.value = true
    try {
      for (const item of [...pending.value]) {
        if (!live) break
        item.error = ''
        if (!item.name.trim() || item.name.length > 100 || item.name.includes('\0')) {
          item.status = 'error'
          item.error = '请填写 1–100 字的有效素材名称。'
          continue
        }
        if (!uploadAvailable.value) {
          item.status = 'error'
          item.error = '素材空间已满，请先删除不再需要的图片。'
          continue
        }
        item.status = 'uploading'
        try {
          const asset = await libraryService.uploadAsset(item.file, item.name, kind.value)
          if (!live) break
          item.status = 'done'
          if (data.value) {
            data.value.items.unshift(asset)
            data.value.usage.count++
            data.value.usage.bytes += asset.size_bytes
          }
        } catch (cause) {
          if (!live) break
          item.status = 'error'
          item.error = cause instanceof Error ? cause.message : '上传失败，请重试。'
          onError(cause)
        }
      }
      if (!live) return
      success.value = pending.value.length
        ? `已保存 ${completed.value} 张，失败项可修改后重试。`
        : `已保存 ${completed.value} 张素材。`
    } finally {
      if (live) {
        uploading.value = false
        await load()
      }
    }
  }

  /** 删除只移除持久素材；关联配方保留，由服务端标记参考图缺失。 */
  async function remove() {
    if (!selectedDelete.value || deleting.value || uploading.value) return
    deleting.value = true
    deleteError.value = ''
    try {
      await libraryService.deleteAsset(selectedDelete.value.id)
      if (!live) return
      selectedDelete.value = null
      success.value = '已删除素材。'
      await load()
    } catch (cause) {
      if (live) {
        deleteError.value = cause instanceof Error ? cause.message : '删除失败，请重试。'
        onError(cause)
      }
    } finally {
      if (live) deleting.value = false
    }
  }

  onMounted(load)
  onUnmounted(() => {
    live = false
    version++
    clearQueue()
  })
  return {
    data,
    loading,
    uploading,
    error,
    success,
    queue,
    pending,
    completed,
    kind,
    filter,
    query,
    selectedDelete,
    deleting,
    deleteError,
    shown,
    uploadAvailable,
    load,
    removeQueued,
    clearQueue,
    chooseFile,
    upload,
    remove,
  }
}
