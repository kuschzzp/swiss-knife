/** 后台页面协调器：按当前功能加载数据，维护筛选、编辑状态和权限变化，具体表单仍在独立模块。 */
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  IconDashboard,
  IconServer2,
  IconBooks,
  IconSettings,
  IconHistory,
  IconSparkles,
} from '@tabler/icons-vue'
import { ApiError, statusLabels } from '../../api'
import type { JobStatus } from '../../api'
import { adminApi } from './service'
import type {
  AdminChannel,
  AdminEditorSelection,
  AdminJobPage,
  AdminModel,
  AdminOverview,
  AdminPolicy,
  AdminTemplate,
} from './types'
import { useStudio } from '../../studio'
import { toastSuccess } from '../../shared/toasts.ts'
import { useAdminDeletion } from './useAdminDeletion.ts'
export function useAdminConsole() {
  const sections = [
    { id: 'dashboard', name: '运营概览', icon: IconDashboard },
    { id: 'channels', name: '渠道与模型', icon: IconServer2 },
    { id: 'templates', name: '提示词模板', icon: IconBooks },
    { id: 'library', name: '素材与来源', icon: IconSparkles },
    { id: 'policy', name: '站点配额', icon: IconSettings },
    { id: 'jobs', name: '任务记录', icon: IconHistory },
  ] as const
  type Section = (typeof sections)[number]['id']
  const route = useRoute()
  const { session, ready, handleUnauthorized, signOut, loadModels } = useStudio()
  const canManage = computed(() => Boolean(session.value.user?.is_superuser))
  const section = computed(
    () =>
      sections.find(
        (item) => item.id === (route.query.tab === 'models' ? 'channels' : route.query.tab),
      ) ?? sections[0],
  )
  const libraryRefresh = ref(0)
  const overview = ref<AdminOverview | null>(null)
  const channels = ref<AdminChannel[]>([])
  const models = ref<AdminModel[]>([])
  const templates = ref<AdminTemplate[]>([])
  const policy = ref<AdminPolicy | null>(null)
  const jobs = ref<AdminJobPage | null>(null)
  const policyDraft = ref<AdminPolicy>({
    daily_user_limit: 50,
    daily_site_limit: 1000,
  })
  const editor = ref<AdminEditorSelection | null>(null)
  const catalogChannel = ref<AdminChannel | null>(null)
  const detailId = ref<string | null>(null)
  const status = ref<JobStatus | ''>('')
  const searchDraft = ref('')
  const search = ref('')
  const dateFrom = ref('')
  const dateTo = ref('')
  const activeFrom = ref('')
  const activeTo = ref('')
  const channelFilter = ref<number | ''>('')
  const page = ref(1)
  const loading = ref(false)
  const error = ref('')
  const saveBusy = ref(false)
  const logoutBusy = ref(false)
  // 页面、筛选或账号变化后旧响应必须失效，避免后台数据回写到新的工作上下文。
  let loadVersion = 0
  const statusOptions = [
    { value: '', label: '全部状态' },
    ...Object.entries(statusLabels).map(([value, label]) => ({ value, label })),
  ]
  const channelOptions = computed(() => [
    { value: '', label: '全部渠道' },
    ...channels.value.map((row) => ({ value: row.id, label: row.name })),
  ])
  const policyChanged = computed(
    () =>
      policy.value &&
      (policy.value.daily_user_limit !== policyDraft.value.daily_user_limit ||
        policy.value.daily_site_limit !== policyDraft.value.daily_site_limit),
  )
  const today = computed(() =>
    new Intl.DateTimeFormat('zh-CN', {
      month: 'long',
      day: 'numeric',
      weekday: 'long',
      timeZone: 'Asia/Shanghai',
    }).format(new Date()),
  )
  function link(tab: Section) {
    return { name: 'admin', query: tab === 'dashboard' ? {} : { tab } }
  }
  function manageError(cause: unknown) {
    if (cause instanceof ApiError && cause.status === 401) handleUnauthorized(cause, false)
    return cause instanceof Error ? cause.message : '操作未完成，请重试。'
  }
  /** 各功能只加载自身需要的数据；服务端负责查询范围和权限。silent 供轮询使用，不触发整页骨架。 */
  async function load(options?: { silent?: boolean }) {
    if (!ready.value || !canManage.value) return
    const version = ++loadVersion
    if (!options?.silent) {
      loading.value = true
      error.value = ''
    }
    try {
      const tab = section.value.id
      if (tab === 'library') {
        libraryRefresh.value++
      } else if (tab === 'dashboard') {
        const [summary, limits] = await Promise.all([
          adminApi<AdminOverview>('dashboard/'),
          adminApi<AdminPolicy>('policy/'),
        ])
        if (version === loadVersion) {
          overview.value = summary
          policy.value = limits
        }
      } else if (tab === 'channels') {
        const [list, configured] = await Promise.all([
          adminApi<AdminChannel[]>('channels/'),
          adminApi<AdminModel[]>('models/'),
        ])
        if (version === loadVersion) {
          channels.value = list
          models.value = configured
        }
      } else if (tab === 'templates') {
        const list = await adminApi<AdminTemplate[]>('templates/')
        if (version === loadVersion) templates.value = list
      } else if (tab === 'policy') {
        const limits = await adminApi<AdminPolicy>('policy/')
        if (version === loadVersion) {
          policy.value = limits
          policyDraft.value = { ...limits }
        }
      } else {
        const query = new URLSearchParams({ page: String(page.value) })
        if (status.value) query.set('status', status.value)
        if (search.value) query.set('q', search.value)
        if (channelFilter.value !== '') query.set('channel_id', String(channelFilter.value))
        if (activeFrom.value) query.set('created_from', activeFrom.value)
        if (activeTo.value) query.set('created_to', activeTo.value)
        const [list, available] = await Promise.all([
          adminApi<AdminJobPage>(`jobs/?${query}`),
          adminApi<AdminChannel[]>('channels/'),
        ])
        if (version === loadVersion) {
          jobs.value = list
          channels.value = available
        }
      }
    } catch (cause) {
      if (version === loadVersion) error.value = manageError(cause)
    } finally {
      if (version === loadVersion) loading.value = false
    }
  }
  watch([() => section.value.id, () => session.value.user?.username], () => {
    error.value = ''
    editor.value = null
    catalogChannel.value = null
    detailId.value = null
    status.value = ''
    channelFilter.value = ''
    searchDraft.value = ''
    search.value = ''
    dateFrom.value = ''
    dateTo.value = ''
    activeFrom.value = ''
    activeTo.value = ''
    page.value = 1
  })
  watch(
    [
      ready,
      canManage,
      () => session.value.user?.username,
      () => section.value.id,
      page,
      status,
      search,
      channelFilter,
      activeFrom,
      activeTo,
    ],
    () => {
      if (canManage.value) void load()
      else loadVersion += 1
    },
    { immediate: true },
  )
  /** 运营概览每 10 秒静默轮询；页面不可见时跳过本轮，切换功能或退出登录即停止。 */
  let pollTimer: ReturnType<typeof setInterval> | undefined
  watch(
    [ready, canManage, () => section.value.id],
    () => {
      clearInterval(pollTimer)
      pollTimer = undefined
      if (!ready.value || !canManage.value || section.value.id !== 'dashboard') return
      pollTimer = setInterval(() => {
        if (document.visibilityState === 'visible') void load({ silent: true })
      }, 10_000)
    },
    { immediate: true },
  )
  onUnmounted(() => clearInterval(pollTimer))
  /** 输入草稿与已提交筛选分开，避免在日期或关键词输入一半时请求后台。 */
  function applyFilters() {
    error.value = ''
    if (
      [dateFrom.value, dateTo.value].some((value) => value && !/^\d{4}-\d{2}-\d{2}$/.test(value))
    ) {
      error.value = '日期请填写 YYYY-MM-DD，例如 2026-11-14。'
      return
    }
    if (dateFrom.value && dateTo.value && dateFrom.value > dateTo.value) {
      error.value = '开始日期不能晚于结束日期。'
      return
    }
    search.value = searchDraft.value.trim()
    activeFrom.value = dateFrom.value
    activeTo.value = dateTo.value
    page.value = 1
    void load()
  }
  function clearFilters() {
    searchDraft.value = ''
    search.value = ''
    dateFrom.value = ''
    dateTo.value = ''
    activeFrom.value = ''
    activeTo.value = ''
    status.value = ''
    channelFilter.value = ''
    page.value = 1
  }
  /** 配额先做表单有效性检查，再以服务端更新结果替换本地草稿。 */
  async function savePolicy(event: SubmitEvent) {
    if (!policyChanged.value || saveBusy.value) return
    const invalid = (event.currentTarget as HTMLFormElement).querySelector<HTMLInputElement>(
      'input:invalid',
    )
    if (invalid) {
      error.value = '额度需要填写 0 到 2,147,483,647 之间的整数。'
      invalid.focus()
      return
    }
    saveBusy.value = true
    error.value = ''
    try {
      const updated = await adminApi<AdminPolicy>('policy/', 'PUT', policyDraft.value)
      policy.value = updated
      policyDraft.value = { ...updated }
      toastSuccess('已更新每日额度。')
    } catch (cause) {
      error.value = manageError(cause)
    } finally {
      saveBusy.value = false
    }
  }
  /** 渠道开关成功后同步前台模型目录，保留已加密密钥而不读取其原文。 */
  async function toggleChannel(item: AdminChannel) {
    if (saveBusy.value) return
    saveBusy.value = true
    error.value = ''
    try {
      await adminApi(`channels/${item.id}/`, 'PUT', {
        name: item.name,
        protocol: item.protocol,
        base_url: item.base_url,
        priority: item.priority,
        reference_field: item.reference_field,
        enabled: !item.enabled,
        api_key: '',
      })
      await load()
      void loadModels()
    } catch (cause) {
      error.value = manageError(cause)
    } finally {
      saveBusy.value = false
    }
  }
  async function leave() {
    logoutBusy.value = true
    error.value = ''
    try {
      await signOut()
    } catch (cause) {
      error.value = manageError(cause)
    } finally {
      logoutBusy.value = false
    }
  }
  /** 渠道首次保存后继续打开模型目录，使配置流程在同一上下文中完成。 */
  function saved(message: string, record?: AdminChannel | AdminTemplate) {
    const changed = editor.value?.section
    const removed = editor.value?.removing
    editor.value = null
    toastSuccess(message)
    void load()
    if (changed === 'channels') {
      void loadModels()
      if (!removed && record) catalogChannel.value = record as AdminChannel
    }
  }
  function catalogSaved() {
    catalogChannel.value = null
    toastSuccess('已保存渠道启用模型，创作台已同步。')
    void load()
    void loadModels()
  }
  /** 删除模型后刷新后台和创作台目录，保留弹窗以继续管理其他模型。 */
  function catalogChanged() {
    void load()
    void loadModels()
  }

  const { deleting, deleteError, confirmRemoval } = useAdminDeletion(
    editor,
    canManage,
    saved,
    manageError,
  )

  return {
    libraryRefresh,
    sections,
    canManage,
    section,
    overview,
    channels,
    models,
    templates,
    policy,
    jobs,
    policyDraft,
    editor,
    catalogChannel,
    detailId,
    status,
    searchDraft,
    search,
    dateFrom,
    dateTo,
    activeFrom,
    activeTo,
    channelFilter,
    page,
    loading,
    error,
    deleting,
    deleteError,
    confirmRemoval,
    saveBusy,
    logoutBusy,
    statusOptions,
    channelOptions,
    policyChanged,
    today,
    link,
    manageError,
    load,
    applyFilters,
    clearFilters,
    savePolicy,
    toggleChannel,
    leave,
    saved,
    catalogSaved,
    catalogChanged,
    session,
  }
}
