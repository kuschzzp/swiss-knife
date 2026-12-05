/** 灵感列表与收藏状态；通过请求版本和组件存活标记隔离旧响应，避免筛选或账号切换后回写。 */
import { onUnmounted, ref } from 'vue'
import { libraryService } from './service'
import type { LibraryItem, LibraryPage } from './types'

export function useLibraryCatalog(onError: (error: unknown) => void) {
  const result = ref<LibraryPage | null>(null)
  const loading = ref(false)
  const error = ref('')
  const favoriteBusy = ref(new Set<string>())
  let version = 0
  let live = true
  onUnmounted(() => {
    live = false
    version++
  })
  /** 连续切换筛选时只接受最新请求，组件卸载会使所有在途响应失效。append 用于滚动加载追加下一页。 */
  async function load(query: Parameters<typeof libraryService.items>[0], append = false) {
    const request = ++version
    loading.value = true
    error.value = ''
    try {
      const data = await libraryService.items(query)
      if (live && request === version) {
        result.value =
          append && result.value ? { ...data, items: [...result.value.items, ...data.items] } : data
      }
    } catch (cause) {
      if (live && request === version) {
        error.value = (cause as Error).message
        onError(cause)
      }
    } finally {
      if (live && request === version) loading.value = false
    }
  }
  /** 按条目互斥操作，只有服务端成功后才更新收藏图标，避免误报已保存。 */
  async function toggleFavorite(item: LibraryItem) {
    if (favoriteBusy.value.has(item.id)) return
    favoriteBusy.value.add(item.id)
    error.value = ''
    const selected = !item.favorite
    try {
      await libraryService.favorite(item.id, selected)
      if (!live) return
      item.favorite = selected
      return selected
    } catch (cause) {
      if (live) {
        error.value = (cause as Error).message
        onError(cause)
      }
    } finally {
      if (live) favoriteBusy.value.delete(item.id)
    }
  }
  return { result, loading, error, favoriteBusy, load, toggleFavorite }
}
