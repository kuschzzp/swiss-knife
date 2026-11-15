import { ref } from 'vue'
import type { Ref } from 'vue'
import { api, ApiError, pending } from '../../api'
import type { Job, JobPage, Session } from '../../api'

export function useJobs(session: Ref<Session>, getVersion: () => number, quotaDue: () => boolean, refreshSession: () => Promise<void>) {
  const jobs = ref<Job[]>([])
  function upsertJob(job: Job) {
    const index = jobs.value.findIndex(item => item.id === job.id)
    if (index < 0) jobs.value = [job, ...jobs.value].sort((a, b) => b.created_at.localeCompare(a.created_at))
    else jobs.value[index] = job
  }

  async function loadRecent() {
    const version = getVersion()
    const page = await api<JobPage>('jobs/?page=1')
    if (version === getVersion()) page.items.forEach(upsertJob)
    return page
  }

  let polling = false
  async function pollJobs() {
    if (polling || !session.value.user || document.hidden) return
    const now = Date.now()
    if (jobs.value.some(job => job.expires_at && Date.parse(job.expires_at) <= now)) {
      jobs.value = jobs.value.filter(job => !job.expires_at || Date.parse(job.expires_at) > now)
    }
    const active = jobs.value.filter(pending)
    const refreshQuota = quotaDue()
    if (!active.length && !refreshQuota) return
    const version = getVersion()
    polling = true
    try {
      const results = await Promise.allSettled(active.map(job => api<Job>(`jobs/${job.id}/`)))
      if (version !== getVersion()) return
      let settled = false
      results.forEach((result, index) => {
        if (result.status === 'fulfilled') {
          upsertJob(result.value)
          if (!pending(result.value)) settled = true
        } else if (result.reason instanceof ApiError && result.reason.status === 404) {
          jobs.value = jobs.value.filter(job => job.id !== active[index].id)
          settled = true
        }
      })
      const invalidSession = results.some(result => result.status === 'rejected' && result.reason instanceof ApiError && result.reason.status === 401)
      if (settled || refreshQuota || invalidSession) {
        await refreshSession().catch(() => undefined)
      }
    } finally {
      polling = false
    }
  }

  return { jobs, upsertJob, loadRecent, pollJobs }
}
