/** 失败任务的一键重试：保留原任务参数与参考图，网络中断时复用同一幂等编号。 */
import type { Ref } from 'vue'
import type { Router } from 'vue-router'
import { api, ApiError, requestId } from '../../api.ts'
import type { Job } from '../../domain/types.ts'
import type { StudioContext } from '../../studio.ts'
import { createSubmissionTracker } from './submission.ts'

export function useJobRetry(
  studio: StudioContext,
  router: Router,
  busy: Ref<boolean>,
  error: Ref<string>,
  restoreMissingReferences: (job: Job) => Promise<void>,
) {
  const submissions = createSubmissionTracker<never>(requestId)

  /** 只有用户点击才创建新任务；重复点击、响应丢失及账号切换均不能重复或串号提交。 */
  async function retry(previous: Job) {
    if (busy.value || !studio.ready.value || !studio.requireAccount()) return
    const owner = studio.session.value.user?.username
    const version = studio.identityVersion()
    const sameOwner = () =>
      owner === studio.session.value.user?.username && version === studio.identityVersion()
    const body = new FormData()
    body.append(
      'request_id',
      submissions.requestIdFor({ job_id: previous.id, identity: `${owner}:${version}` }, []),
    )
    busy.value = true
    error.value = ''
    let created: Job | undefined
    let missingReferences = false
    try {
      created = await api<Job>(`jobs/${previous.id}/retry/`, body)
      if (!sameOwner()) return
      studio.upsertJob(created)
      void studio.refreshSession().catch(() => undefined)
      await router.push({ name: 'workspace', params: { id: created.id } })
      // 导航成功才重置；导航意外失败后再次点击仍复用原编号，不再创建第二个任务。
      submissions.reset()
    } catch (cause) {
      if (!sameOwner()) return
      if (created) {
        error.value = '新任务已提交，可在生成记录中查看。'
        return
      }
      if (cause instanceof ApiError && cause.status === 409) {
        submissions.reset()
        if (
          (previous.has_reference || previous.reference_count) &&
          cause.message.includes('参考图')
        )
          missingReferences = true
      }
      studio.handleUnauthorized(cause)
      error.value = cause instanceof Error ? cause.message : '重新生成失败，请稍后重试。'
    } finally {
      busy.value = false
    }
    // 解除禁用后再恢复并聚焦编辑器，否则禁用中的提示词输入框无法接收焦点。
    if (missingReferences && sameOwner()) await restoreMissingReferences(previous)
  }

  return { retry }
}
