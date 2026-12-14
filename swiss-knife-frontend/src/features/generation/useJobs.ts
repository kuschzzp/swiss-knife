/**
 * 当前账号的最近任务缓存与轮询协调器。
 * 通过任务ID更新状态；隐藏页面停止轮询，单个任务失败不会中断其他任务刷新。
 */
import { ref } from 'vue'
import type { Ref } from 'vue'
import { api, ApiError, pending } from '../../api.ts'
import type { Job, JobPage, Session } from '../../api.ts'

export function useJobs(
  session: Ref<Session>,
  getVersion: () => number,
  quotaDue: () => boolean,
  refreshSession: () => Promise<void>,
) {
  const jobs = ref<Job[]>([])
  // 删除标记只属于当前会话版本；阻止在途列表、轮询或详情响应把已删除记录加回来。
  const deletedIds = ref(new Set<string>())
  let deletedVersion = getVersion()
  function isJobDeleted(id: string) {
    return deletedVersion === getVersion() && deletedIds.value.has(id)
  }
  function removeJob(id: string) {
    if (deletedVersion !== getVersion()) {
      deletedVersion = getVersion()
      deletedIds.value = new Set()
    }
    deletedIds.value = new Set([...deletedIds.value, id])
    jobs.value = jobs.value.filter((job) => job.id !== id)
  }
  /** 按任务唯一标识插入或原位更新，保持最近记录按创建时间倒序。 */
  function upsertJob(job: Job) {
    if (isJobDeleted(job.id)) return
    const index = jobs.value.findIndex((item) => item.id === job.id)
    if (index < 0)
      jobs.value = [job, ...jobs.value].sort((a, b) => b.created_at.localeCompare(a.created_at))
    else jobs.value[index] = job
  }

  /** 只把当前身份的列表结果并入缓存，防止旧会话响应污染新会话。 */
  async function loadRecent() {
    const version = getVersion()
    const page = await api<JobPage>('jobs/?page=1')
    if (version === getVersion()) page.items.forEach(upsertJob)
    return page
  }

  let polling = false
  /** 合并进行中任务的刷新结果；终态、失效任务与额度到期时触发会话刷新。 */
  async function pollJobs() {
    if (
      polling ||
      !session.value.user ||
      session.value.user.must_change_password ||
      document.hidden
    )
      return
    const now = Date.now()
    if (jobs.value.some((job) => job.expires_at && Date.parse(job.expires_at) <= now)) {
      jobs.value = jobs.value.filter((job) => !job.expires_at || Date.parse(job.expires_at) > now)
    }
    const active = jobs.value.filter(pending)
    const refreshQuota = quotaDue()
    if (!active.length && !refreshQuota) return
    const version = getVersion()
    polling = true
    try {
      const results = await Promise.allSettled(active.map((job) => api<Job>(`jobs/${job.id}/`)))
      if (version !== getVersion()) return
      // 到达终态或被七日清理删除的任务，都会引发额度/会话的后续刷新。
      let settled = false
      results.forEach((result, index) => {
        if (result.status === 'fulfilled') {
          upsertJob(result.value)
          if (!pending(result.value)) settled = true
        } else if (result.reason instanceof ApiError && result.reason.status === 404) {
          jobs.value = jobs.value.filter((job) => job.id !== active[index].id)
          settled = true
        }
      })
      // 单个401不直接使用旧响应清空状态，而是重新查询会话确认身份。
      const invalidSession = results.some(
        (result) =>
          result.status === 'rejected' &&
          result.reason instanceof ApiError &&
          (result.reason.status === 401 ||
            (result.reason.status === 403 && result.reason.message === '请先修改临时密码。')),
      )
      if (settled || refreshQuota || invalidSession) {
        await refreshSession().catch(() => undefined)
      }
    } finally {
      polling = false
    }
  }

  return { jobs, upsertJob, removeJob, isJobDeleted, loadRecent, pollJobs }
}
