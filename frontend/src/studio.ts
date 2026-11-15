import { inject, ref } from 'vue'
import type { InjectionKey } from 'vue'
import { api, ApiError } from './api'
import type { Session } from './api'
import { useDraft } from './features/generation/useDraft'
import { useJobs } from './features/generation/useJobs'
import { useCatalog } from './features/generation/useCatalog'

export type AuthMode = 'login' | 'register'

export function createStudio() {
  const session = ref<Session>({ user: null, quota: null })
  const ready = ref(false)
  const authMode = ref<AuthMode | null>(null)
  const sessionError = ref('')
  const railOpen = ref(true)
  let sessionVersion = 0
  let lastQuotaRefresh = 0
  const { models, modelsError, modelsLoading, loadModels } = useCatalog(
    () => sessionVersion, () => draft.model, () => draft.templateRequiresReference, id => selectModel(id),
  )
  const { draft, selectedModel, resetDraft, applyTemplate, selectModel } = useDraft(models)
  const { jobs, upsertJob, loadRecent, pollJobs } = useJobs(
    session, () => sessionVersion, () => Date.now() - lastQuotaRefresh > 60_000,
    async () => { lastQuotaRefresh = Date.now(); await refreshSession() },
  )
  async function refreshSession() {
    const version = sessionVersion
    const next = await api<Session>('session/')
    if (version !== sessionVersion) return
    const previous = session.value.user
    const changed = previous && previous.username !== next.user?.username
    if (changed) {
      sessionVersion += 1
      jobs.value = []
      models.value = []
      modelsLoading.value = false
      resetDraft()
    }
    session.value = next
    lastQuotaRefresh = Date.now()
    if (changed && next.user) void Promise.allSettled([loadModels(), loadRecent()])
  }

  async function initialize() {
    ready.value = false
    sessionError.value = ''
    try {
      await refreshSession()
      if (session.value.user) await Promise.allSettled([loadModels(), loadRecent()])
    } catch (error) {
      sessionError.value = (error as Error).message
    } finally {
      ready.value = true
    }
  }

  async function authenticate(mode: AuthMode | 'admin/login', username: string, password: string) {
    const previous = session.value.user?.username
    session.value = await api<Session>(`${mode}/`, { username, password })
    sessionVersion += 1
    jobs.value = []
    if (previous && previous !== session.value.user?.username) {
      models.value = []
      resetDraft()
    }
    lastQuotaRefresh = Date.now()
    authMode.value = null
    void Promise.allSettled([loadModels(), loadRecent()])
  }

  async function signOut() {
    await api('logout/', {})
    sessionVersion += 1
    session.value = { user: null, quota: null }
    jobs.value = []
    models.value = []
    modelsLoading.value = false
    resetDraft()
  }

  function requireAccount() {
    if (session.value.user) return true
    authMode.value = 'login'
    return false
  }

  function handleUnauthorized(error: unknown, openDialog = true) {
    if (error instanceof ApiError && error.status === 401) {
      sessionVersion += 1
      session.value = { user: null, quota: null }
      jobs.value = []
      models.value = []
      modelsLoading.value = false
      if (openDialog) authMode.value = 'login'
    }
  }

  return {
    session, ready, sessionError, authMode, jobs, models, modelsError, modelsLoading, railOpen,
    draft, selectedModel, initialize, authenticate, signOut, requireAccount, handleUnauthorized,
    resetDraft, applyTemplate, selectModel, upsertJob, loadRecent, loadModels, refreshSession, pollJobs,
  }
}

export const studioKey: InjectionKey<ReturnType<typeof createStudio>> = Symbol('studio')

export function useStudio() {
  const studio = inject(studioKey)
  if (!studio) throw new Error('Studio context is missing')
  return studio
}
