/**
 * 应用级工作室上下文：组合会话、草稿、模型目录、任务缓存与素材绑定。
 * 会话版本号是所有异步结果的身份边界；退出或失效时集中清理私人状态。
 */
import { inject, ref } from 'vue'
import type { InjectionKey } from 'vue'
import { api, ApiError } from './api.ts'
import type { Session, CaptchaVerification, RegistrationVerification } from './api.ts'
import { useDraft } from './features/generation/useDraft.ts'
import { useJobs } from './features/generation/useJobs.ts'
import { useCatalog } from './features/generation/useCatalog.ts'
import { useLibraryBindings } from './features/generation/useLibraryBindings.ts'
import { createToolDrafts } from './features/tools/toolDrafts.ts'

export type AuthMode = 'login' | 'register'

/** 每个应用根实例创建一次，由 provide/inject 共享，不使用跨实例模块级私人状态。 */
export function createStudio() {
  const session = ref<Session>({ user: null, quota: null })
  const ready = ref(false)
  const authMode = ref<AuthMode | null>(null)
  const sessionError = ref('')
  const toolDrafts = createToolDrafts()
  let sessionVersion = 0
  let sessionReadVersion = 0
  let lastQuotaRefresh = 0
  const { models, modelsError, modelsLoading, modelsLoaded, loadModels } = useCatalog(
    () => sessionVersion,
    () => draft.model,
    () => draft.templateRequiresReference,
    (id) => selectModel(id),
  )
  const draftContext = useDraft(models)
  const {
    draft,
    selectedModel,
    resetDraft,
    applyTemplate,
    selectModel,
    appendReferences,
    removeReference,
  } = draftContext
  const libraryBindings = useLibraryBindings(draftContext, models, () => sessionVersion)
  const { jobs, upsertJob, removeJob, isJobDeleted, loadRecent, pollJobs } = useJobs(
    session,
    () => sessionVersion,
    () => Date.now() - lastQuotaRefresh > 60_000,
    async () => {
      lastQuotaRefresh = Date.now()
      await refreshSession()
    },
  )
  /** 私人状态只有一个清理入口，防止401、主动退出和被动换号出现遗漏。 */
  function clearPrivateState() {
    jobs.value = []
    models.value = []
    modelsLoading.value = false
    modelsLoaded.value = false
    resetDraft()
    toolDrafts.clear()
  }

  /** 写操作返回新会话时使旧读取失效，避免兑换到账后被较早的余额响应覆盖。 */
  function applySession(value: Session) {
    sessionReadVersion++
    session.value = value
    lastQuotaRefresh = Date.now()
  }

  /** 读取会话并检测身份变化；版本号变动后，所有旧身份的异步结果均失效。 */
  async function refreshSession() {
    const version = sessionVersion
    const readVersion = ++sessionReadVersion
    const next = await api<Session>('session/')
    if (version !== sessionVersion || readVersion !== sessionReadVersion) return
    const previous = session.value.user
    const changed =
      previous &&
      (previous.username !== next.user?.username ||
        (!previous.must_change_password && next.user?.must_change_password))
    if (changed) {
      sessionVersion += 1
      clearPrivateState()
    }
    session.value = next
    lastQuotaRefresh = Date.now()
    if (changed && next.user && !next.user.must_change_password)
      void Promise.allSettled([loadModels(), loadRecent()])
  }

  /** 会话确认与目录/历史加载分离，后台鉴权不必等待生图目录的网络延迟。 */
  async function initialize() {
    ready.value = false
    sessionError.value = ''
    try {
      await refreshSession()
    } catch (error) {
      sessionError.value = (error as Error).message
    } finally {
      ready.value = true
    }
    // 身份已明确后再后台加载业务目录，避免模型或历史请求拖慢登录边界。
    if (!sessionError.value && session.value.user && !session.value.user.must_change_password)
      void Promise.allSettled([loadModels(), loadRecent()])
  }

  /** 登录成功后更新身份版本与缓存；新账号不能继承上一个账号的私人草稿。 */
  async function authenticate(
    mode: AuthMode | 'admin/login',
    username: string,
    password: string,
    verification: CaptchaVerification | RegistrationVerification,
  ) {
    const previous = session.value.user?.username
    session.value = await api<Session>(`${mode}/`, {
      username,
      password,
      captcha_id: verification.captcha_id,
      captcha_answer: verification.captcha_answer,
      ...(mode === 'register' && 'password_confirmation' in verification
        ? { password_confirmation: verification.password_confirmation }
        : {}),
    })
    sessionVersion += 1
    jobs.value = []
    if (previous && previous !== session.value.user?.username) clearPrivateState()
    lastQuotaRefresh = Date.now()
    authMode.value = null
    if (!session.value.user?.must_change_password)
      void Promise.allSettled([loadModels(), loadRecent()])
  }

  /** 服务端注销成功后再清空客户端；注销请求失败时保留可重试状态。 */
  async function signOut() {
    await api('logout/', {})
    sessionVersion += 1
    session.value = { user: null, quota: null }
    clearPrivateState()
  }

  /** 已登录直接继续，否则由壳层进入认证页并由调用方停止当前操作。 */
  function requireAccount() {
    if (session.value.user) return true
    authMode.value = 'login'
    return false
  }

  /** 统一处理401；其他业务或网络错误由各功能显示，不误清空会话。 */
  function handleUnauthorized(error: unknown, openDialog = true) {
    if (
      error instanceof ApiError &&
      error.status === 403 &&
      error.message === '请先修改临时密码。' &&
      session.value.user
    ) {
      sessionVersion += 1
      clearPrivateState()
      session.value.user.must_change_password = true
      return
    }
    if (error instanceof ApiError && error.status === 401) {
      sessionVersion += 1
      session.value = { user: null, quota: null }
      clearPrivateState()
      if (openDialog) authMode.value = 'login'
    }
  }

  return {
    session,
    identityVersion: () => sessionVersion,
    ready,
    sessionError,
    authMode,
    toolDrafts,
    jobs,
    models,
    modelsError,
    modelsLoading,
    modelsLoaded,
    draft,
    selectedModel,
    initialize,
    authenticate,
    signOut,
    requireAccount,
    handleUnauthorized,
    resetDraft,
    applyTemplate,
    selectModel,
    appendReferences,
    removeReference,
    upsertJob,
    removeJob,
    isJobDeleted,
    loadRecent,
    loadModels,
    refreshSession,
    applySession,
    pollJobs,
    ...libraryBindings,
  }
}

/** 页面与功能组合函数依赖的稳定上下文类型，避免各处重复推导。 */
export type StudioContext = ReturnType<typeof createStudio>

export const studioKey: InjectionKey<StudioContext> = Symbol('studio')

/** 页面与功能模块通过此入口获取同一个上下文，缺少应用提供者时尽早报错。 */
export function useStudio() {
  const studio = inject(studioKey)
  if (!studio) throw new Error('Studio context is missing')
  return studio
}
