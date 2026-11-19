/** 从路由读取单个任务，复用应用任务缓存，并阻止过期路由请求写回页面。 */
import { computed, ref, watch } from 'vue'
import type { RouteLocationNormalizedLoaded } from 'vue-router'
import { api } from '../../shared/http.ts'
import type { Job, JobImage } from '../../domain/types.ts'
import type { StudioContext } from '../../studio.ts'

export function useJobDetail(studio: StudioContext, route: RouteLocationNormalizedLoaded) {
  const { session, jobs, upsertJob, isJobDeleted, handleUnauthorized } = studio
  const selectedIndex = ref(0)
  const selectedId = computed(() => String(route.params.id || ''))
  const job = computed(
    () => session.value.user && jobs.value.find((item) => item.id === selectedId.value),
  )
  const image = computed(() =>
    job.value ? job.value.images[selectedIndex.value] || job.value.images[0] : undefined,
  )
  const preview = ref<JobImage | null>(null)
  const detailLoading = ref(false)
  const detailError = ref('')

  watch([() => session.value.user, () => isJobDeleted(selectedId.value)], () => {
    preview.value = null
  })

  watch(
    [selectedId, () => session.value.user, () => isJobDeleted(selectedId.value)],
    async ([id, user, deleted], _, onCleanup) => {
      selectedIndex.value = 0
      detailError.value = ''
      detailLoading.value = false
      if (deleted) {
        detailError.value = '这条生成记录已删除。'
        return
      }
      if (!id || !user || jobs.value.some((item) => item.id === id)) return
      let ignored = false
      // 快速切换任务或账号时，旧请求可以完成，但它的结果不再改变当前页面。
      onCleanup(() => {
        ignored = true
      })
      detailLoading.value = true
      try {
        const detail = await api<Job>(`jobs/${encodeURIComponent(id)}/`)
        if (!ignored) upsertJob(detail)
      } catch (cause) {
        if (!ignored) {
          handleUnauthorized(cause)
          detailError.value = (cause as Error).message
        }
      } finally {
        if (!ignored) detailLoading.value = false
      }
    },
    { immediate: true },
  )

  return { selectedIndex, selectedId, job, image, preview, detailLoading, detailError }
}
