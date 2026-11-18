/** 私人素材用例：文件选择、预览回收、上传、分类及删除确认状态。 */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useObjectUrl } from '../../shared/useObjectUrl'
import { libraryService } from './service'
import type { AssetKind, AssetPage, LibraryAsset } from './types'

/** 面板以用户名作为 key；卸载后不允许旧账号请求继续写入显示状态。 */
export function useAssets(onError: (cause: unknown) => void) {
  const data = ref<AssetPage | null>(null)
  const loading = ref(false),
    uploading = ref(false),
    error = ref(''),
    success = ref('')
  const file = ref<File | null>(null)
  const preview = useObjectUrl(file)
  const name = ref(''),
    kind = ref<AssetKind>('other'),
    filter = ref('')
  const selectedDelete = ref<LibraryAsset | null>(null),
    deleting = ref(false),
    deleteError = ref('')
  let live = true
  let version = 0
  const shown = computed(
    () => data.value?.items.filter((asset) => !filter.value || asset.kind === filter.value) || [],
  )
  const uploadAvailable = computed(
    () => !data.value || data.value.usage.count < data.value.usage.max_count,
  )

  function fail(cause: unknown) {
    error.value = cause instanceof Error ? cause.message : '操作未完成，请重试。'
    onError(cause)
  }

  /** 刷新和上传完成后的重载可能交错，仅最新请求可以更新列表。 */
  async function load() {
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

  function clearFile() {
    file.value = null
  }

  /** 前端先做快速格式检查；像素数、动图与实际内容仍由后端验证。 */
  function chooseFile(event: Event) {
    const input = event.target as HTMLInputElement
    const next = input.files?.[0]
    input.value = ''
    if (!next) return
    if (
      !['image/png', 'image/jpeg', 'image/webp'].includes(next.type) ||
      next.size < 1 ||
      next.size > 10 * 1024 * 1024
    ) {
      error.value = '请选择 10 MB 以内的 PNG、JPEG 或 WebP 图片。'
      return
    }
    file.value = next
    if (!name.value.trim()) name.value = next.name.replace(/\.[^.]+$/, '').slice(0, 100)
    error.value = ''
    success.value = ''
  }

  async function upload() {
    if (uploading.value) return
    error.value = ''
    success.value = ''
    if (!file.value || !name.value.trim()) {
      error.value = '请先选择图片并填写素材名称。'
      return
    }
    uploading.value = true
    try {
      await libraryService.uploadAsset(file.value, name.value, kind.value)
      if (!live) return
      clearFile()
      name.value = ''
      success.value = '素材已保存，下次创作可以直接使用。'
      await load()
    } catch (cause) {
      if (live) fail(cause)
    } finally {
      if (live) uploading.value = false
    }
  }

  /** 删除只移除持久素材；关联配方保留，由服务端标记参考图缺失。 */
  async function remove() {
    if (!selectedDelete.value || deleting.value) return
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
    clearFile()
  })
  return {
    data,
    loading,
    uploading,
    error,
    success,
    file,
    preview,
    name,
    kind,
    filter,
    selectedDelete,
    deleting,
    deleteError,
    shown,
    uploadAvailable,
    load,
    clearFile,
    chooseFile,
    upload,
    remove,
  }
}
