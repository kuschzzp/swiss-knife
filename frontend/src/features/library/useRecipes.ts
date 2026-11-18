/** 私人配方列表用例；套用动作由工作台协调器负责，本模块仅管理查询与删除。 */
import { onMounted, onUnmounted, ref } from 'vue'
import { libraryService } from './service'
import type { LibraryRecipe } from './types'

export function useRecipes(onError: (cause: unknown) => void) {
  const rows = ref<LibraryRecipe[]>([])
  const loading = ref(false),
    error = ref(''),
    deleting = ref(false)
  const removing = ref<LibraryRecipe | null>(null)
  let live = true
  let version = 0

  /** 使用请求版本号防止刷新重叠；切换账号导致卸载后不再接收旧响应。 */
  async function load() {
    const request = ++version
    loading.value = true
    error.value = ''
    try {
      const data = await libraryService.recipes()
      if (live && request === version) rows.value = data.items
    } catch (cause) {
      if (live && request === version) {
        error.value = cause instanceof Error ? cause.message : '无法读取配方。'
        onError(cause)
      }
    } finally {
      if (live && request === version) loading.value = false
    }
  }

  /** 删除配方不会连带删除个人参考素材或生成记录。 */
  async function remove() {
    if (!removing.value || deleting.value) return
    deleting.value = true
    try {
      await libraryService.deleteRecipe(removing.value.id)
      if (!live) return
      removing.value = null
      await load()
    } catch (cause) {
      if (live) {
        error.value = cause instanceof Error ? cause.message : '删除失败，请重试。'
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
  })
  return { rows, loading, error, removing, deleting, load, remove }
}
