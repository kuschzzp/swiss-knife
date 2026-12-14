/** 用户列表的服务端查询状态写入 URL，跳转任务后可原样返回。 */
import { computed, onScopeDispose, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { adminApi } from './service'
import type { AdminUserPage } from './types'
import { useStudio } from '../../studio'

export function useAdminUsers(overridesOnly = false) {
  const route = useRoute(),
    router = useRouter(),
    studio = useStudio()
  const prefix = overridesOnly ? 'quota_' : 'users_'
  const text = (key: string) =>
    typeof route.query[prefix + key] === 'string' ? (route.query[prefix + key] as string) : ''
  const query = ref(text('q')),
    status = ref(text('status')),
    quota = ref(text('quota')),
    sort = ref(text('sort') || 'newest')
  const page = computed(() => Math.min(10000, Math.max(1, Math.floor(Number(text('page'))) || 1)))
  const result = ref<AdminUserPage | null>(null),
    loading = ref(false),
    error = ref('')
  let version = 0
  function message(cause: unknown) {
    studio.handleUnauthorized(cause, false)
    return cause instanceof Error ? cause.message : '读取用户失败，请重试。'
  }
  async function load() {
    if (!studio.ready.value || !studio.session.value.user?.is_superuser) return
    const current = ++version,
      identity = studio.identityVersion()
    loading.value = true
    error.value = ''
    const params = new URLSearchParams({ page: String(page.value) })
    if (text('q')) params.set('q', text('q'))
    if (['active', 'banned'].includes(text('status'))) params.set('status', text('status'))
    if (overridesOnly) params.set('quota', 'custom')
    else if (['default', 'custom'].includes(text('quota'))) params.set('quota', text('quota'))
    if (text('sort') === 'usage') params.set('sort', 'usage')
    try {
      const value = await adminApi<AdminUserPage>(`users/?${params}`)
      if (current === version && identity === studio.identityVersion()) result.value = value
    } catch (cause) {
      if (current === version && identity === studio.identityVersion()) error.value = message(cause)
    } finally {
      if (current === version) loading.value = false
    }
  }
  function apply(nextPage = 1) {
    void router.replace({
      query: {
        ...route.query,
        [prefix + 'q']: query.value.trim() || undefined,
        [prefix + 'status']: status.value || undefined,
        [prefix + 'quota']: overridesOnly ? undefined : quota.value || undefined,
        [prefix + 'sort']: sort.value === 'newest' ? undefined : sort.value,
        [prefix + 'page']: nextPage > 1 ? String(nextPage) : undefined,
      },
    })
  }
  function reset() {
    query.value = status.value = quota.value = ''
    sort.value = 'newest'
    apply()
  }
  watch(
    [
      () => text('q'),
      () => text('status'),
      () => text('quota'),
      () => text('sort'),
      page,
      studio.ready,
      () => studio.session.value.user?.username,
    ],
    () => {
      query.value = text('q')
      status.value = text('status')
      quota.value = text('quota')
      sort.value = text('sort') || 'newest'
      void load()
    },
    { immediate: true },
  )
  onScopeDispose(() => {
    version++
  })
  return { query, status, quota, sort, page, result, loading, error, apply, reset, load }
}
