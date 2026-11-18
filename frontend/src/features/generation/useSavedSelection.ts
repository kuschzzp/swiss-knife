/** 素材页与工作台共用的“个人素材/配方 → 当前草稿”选择流程。 */
import { onScopeDispose, ref, watch } from 'vue'
import type { Ref } from 'vue'
import type { StudioContext } from '../../studio.ts'
import type { LibraryAsset, LibraryRecipe } from '../library/types.ts'

export function useSavedSelection(
  studio: StudioContext,
  error: Ref<string>,
  afterApply: () => void | Promise<unknown>,
) {
  const selectionBusy = ref(false)
  const pendingSelection = ref<LibraryAsset | LibraryRecipe | null>(null)
  let request = 0
  let disposed = false
  onScopeDispose(() => {
    disposed = true
    request++
  })

  // 确认框中的条目属于打开它的账号；切换账号后不能继续套用旧账号的私人内容。
  watch(
    () => studio.session.value.user?.username,
    () => {
      pendingSelection.value = null
      selectionBusy.value = false
      request++
    },
  )

  /** 先确认是否覆盖，完成文件读取/草稿更新后再交给页面关闭弹窗或跳转。 */
  async function chooseSaved(value: LibraryAsset | LibraryRecipe, confirmed = false) {
    if (selectionBusy.value) return
    const overwritesPrompt = 'prompt' in value && studio.draft.prompt.trim()
    if (!confirmed && 'prompt' in value && (studio.draft.references.length || overwritesPrompt)) {
      pendingSelection.value = value
      return
    }

    selectionBusy.value = true
    error.value = ''
    const current = ++request
    const owner = studio.identityVersion()
    const username = studio.session.value.user?.username
    const active = () =>
      !disposed &&
      current === request &&
      owner === studio.identityVersion() &&
      username === studio.session.value.user?.username
    try {
      if ('prompt' in value) await studio.applyRecipe(value)
      else await studio.setLibraryAsset(value)
      if (!active()) return
      pendingSelection.value = null
      await afterApply()
    } catch (cause) {
      if (!active()) return
      studio.handleUnauthorized(cause)
      error.value = (cause as Error).message
    } finally {
      if (current === request) selectionBusy.value = false
    }
  }

  return { selectionBusy, pendingSelection, chooseSaved }
}
