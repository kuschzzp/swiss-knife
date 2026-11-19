/** 生成记录删除用例：服务端删除成功后才清理缓存，失败保留记录和确认框供重试。 */
import { ref, watch } from 'vue'
import { api, ApiError } from '../../api.ts'
import type { Job } from '../../domain/types.ts'
import type { StudioContext } from '../../studio.ts'
import { toastSuccess } from '../../shared/toasts.ts'

export function useJobDeletion(studio: StudioContext, onRemoved: (job: Job) => void) {
  const selectedDelete = ref<Job | null>(null)
  const deleting = ref(false)
  const deleteError = ref('')

  function confirmDelete(job: Job) {
    if (deleting.value || job.status === 'running') return
    selectedDelete.value = job
    deleteError.value = ''
  }

  watch(
    () => studio.session.value.user?.username,
    () => {
      selectedDelete.value = null
      deleteError.value = ''
    },
  )

  async function remove() {
    const job = selectedDelete.value
    if (!job || deleting.value || !studio.requireAccount()) return
    const owner = studio.session.value.user?.username
    const version = studio.identityVersion()
    const sameOwner = () =>
      owner === studio.session.value.user?.username && version === studio.identityVersion()
    deleting.value = true
    deleteError.value = ''
    try {
      try {
        await api(`jobs/${encodeURIComponent(job.id)}/`, undefined, 'json', 'DELETE')
      } catch (cause) {
        // 首次删除响应丢失后重试可能返回404；记录已不存在，同样应移除本地缓存。
        if (!(cause instanceof ApiError && cause.status === 404)) throw cause
      }
      if (!sameOwner()) return
      studio.removeJob(job.id)
      selectedDelete.value = null
      toastSuccess('已删除生成记录及对应图片。')
      onRemoved(job)
      void studio.refreshSession().catch(() => undefined)
    } catch (cause) {
      if (!sameOwner()) return
      studio.handleUnauthorized(cause)
      deleteError.value = cause instanceof Error ? cause.message : '删除失败，请重试。'
    } finally {
      deleting.value = false
    }
  }

  return { selectedDelete, deleting, deleteError, confirmDelete, remove }
}
