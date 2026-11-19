/** 素材可见性管理：订阅内容自动展示，后台只需隐藏和恢复。 */
import { onUnmounted, ref, watch } from 'vue'
import { adminLibraryService } from './service'
import { toastSuccess } from '../../../shared/toasts'
import type { AdminLibraryItem, AdminLibraryPage } from './types'

export function useAdminLibrary(refreshToken: () => number, onError: (cause: unknown) => void) {
  const data = ref<AdminLibraryPage | null>(null)
  const loading = ref(false),
    busy = ref(false),
    error = ref('')
  const query = ref(''),
    status = ref(''),
    source = ref(''),
    page = ref(1)
  let version = 0
  let live = true
  function fail(cause: unknown) {
    error.value = cause instanceof Error ? cause.message : '操作未完成，请重试。'
    onError(cause)
  }
  /** 只有最新请求能够回写，避免筛选变化或离开页面后被旧响应覆盖。 */
  async function load() {
    const request = ++version
    loading.value = true
    error.value = ''
    try {
      const next = await adminLibraryService.items({
        page: page.value,
        q: query.value,
        status: status.value,
        source: source.value,
      })
      if (live && request === version) data.value = next
    } catch (cause) {
      if (live && request === version) fail(cause)
    } finally {
      if (live && request === version) loading.value = false
    }
  }
  function search() {
    if (page.value !== 1) page.value = 1
    else void load()
  }
  async function toggleStatus(item: AdminLibraryItem) {
    if (busy.value) return
    busy.value = true
    error.value = ''
    try {
      await adminLibraryService.update(item.id, {
        status: item.status === 'published' ? 'hidden' : 'published',
      })
      if (!live) return
      toastSuccess(item.status === 'published' ? '已隐藏素材。' : '已恢复展示。')
      await load()
    } catch (cause) {
      if (live) fail(cause)
    } finally {
      if (live) busy.value = false
    }
  }
  watch([status, source], () => {
    if (page.value === 1) void load()
    else page.value = 1
  })
  watch([refreshToken, page], load, { immediate: true })
  onUnmounted(() => {
    live = false
    version++
  })
  return { data, loading, busy, error, query, status, page, source, load, search, toggleStatus }
}
