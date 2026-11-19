/** 后台渠道与模板共用的删除确认用例：点击入口只选中记录，确认后才发送请求。 */
import { ref, watch } from 'vue'
import type { Ref } from 'vue'
import { ApiError } from '../../shared/http.ts'
import { adminApi } from './service.ts'
import type { AdminEditorSelection } from './types.ts'

export function useAdminDeletion(
  selection: Ref<AdminEditorSelection | null>,
  canManage: Ref<boolean>,
  onDeleted: (message: string) => void,
  handleError: (cause: unknown) => string,
) {
  const deleting = ref(false)
  const deleteError = ref('')
  watch(selection, () => {
    deleteError.value = ''
  })

  async function confirmRemoval() {
    const target = selection.value
    if (!target?.removing || !target.item || deleting.value || !canManage.value) return
    deleting.value = true
    deleteError.value = ''
    try {
      try {
        await adminApi(`${target.section}/${target.item.id}/`, 'DELETE')
      } catch (cause) {
        // 网络丢失首次删除响应时，后续404同样表示目标已删除，不能再次扣留确认框。
        if (!(cause instanceof ApiError && cause.status === 404)) throw cause
      }
      // 账号、页面或所选记录已变化时，旧响应不关闭新的确认框，也不弹出跨上下文通知。
      if (selection.value !== target || !canManage.value) return
      onDeleted(`已删除${target.section === 'channels' ? '渠道' : '模板'}。`)
    } catch (cause) {
      if (selection.value === target && canManage.value) deleteError.value = handleError(cause)
    } finally {
      deleting.value = false
    }
  }

  return { deleting, deleteError, confirmRemoval }
}
