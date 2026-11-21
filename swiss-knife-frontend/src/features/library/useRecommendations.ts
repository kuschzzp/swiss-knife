/** 首页使用同一真实素材目录，不维护另一套固定提示词或假封面。 */
import { onScopeDispose, ref, watch } from 'vue'
import { useStudio } from '../../studio'
import { libraryService } from './service'
import type { LibraryItem } from './types'
import { toastError } from '../../shared/toasts'

export function useRecommendations() {
  const studio = useStudio()
  const items = ref<LibraryItem[]>([])
  const loading = ref(false)
  let revision = 0
  onScopeDispose(() => {
    revision++
  })
  async function load() {
    const current = ++revision
    loading.value = true
    try {
      const page = await libraryService.recommendations()
      if (current === revision) items.value = page.items
    } catch (cause) {
      if (current === revision) toastError((cause as Error).message)
    } finally {
      if (current === revision) loading.value = false
    }
  }
  async function favorite(item: LibraryItem) {
    if (!studio.requireAccount()) return
    const identity = studio.identityVersion()
    try {
      await libraryService.favorite(item.id, !item.favorite)
      if (identity === studio.identityVersion()) item.favorite = !item.favorite
    } catch (cause) {
      studio.handleUnauthorized(cause)
      toastError((cause as Error).message)
    }
  }
  watch(
    () => studio.session.value.user?.username,
    () => {
      items.value = []
      void load()
    },
    { immediate: true },
  )
  return { items, loading, load, favorite }
}
