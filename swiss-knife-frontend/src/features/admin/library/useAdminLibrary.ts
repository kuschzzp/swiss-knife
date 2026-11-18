/** 灵感管理用例协调：列表查询、独立编辑草稿、导入与审核状态。 */
import { onUnmounted, ref, watch } from 'vue'
import { createLibraryEditDraft, MAX_IMPORT_BYTES, parseLibraryImport } from './form'
import { adminLibraryService } from './service'
import type { AdminLibraryItem, AdminLibraryPage, LibraryEditDraft, LibrarySource } from './types'

/** refreshToken 由管理台统一刷新入口驱动，组件只负责呈现和收集事件。 */
export function useAdminLibrary(refreshToken: () => number, onError: (cause: unknown) => void) {
  const data = ref<AdminLibraryPage | null>(null)
  const loading = ref(false),
    busy = ref(false),
    error = ref(''),
    success = ref('')
  const query = ref(''),
    status = ref(''),
    page = ref(1),
    source = ref<LibrarySource>('banana')
  const selected = ref<AdminLibraryItem | null>(null)
  const draft = ref<LibraryEditDraft>({
    title: '',
    description: '',
    category: '人像',
    prompt: '',
    fields: [],
  })
  let version = 0
  let live = true

  function fail(cause: unknown) {
    error.value = cause instanceof Error ? cause.message : '操作未完成，请重试。'
    onError(cause)
  }

  /** 只有最新筛选请求可写入状态，旧分页响应和卸载后的响应全部忽略。 */
  async function load() {
    const request = ++version
    loading.value = true
    error.value = ''
    try {
      const next = await adminLibraryService.items({
        page: page.value,
        q: query.value,
        status: status.value,
      })
      if (live && request === version) data.value = next
    } catch (cause) {
      if (live && request === version) fail(cause)
    } finally {
      if (live && request === version) loading.value = false
    }
  }

  /** 回到第一页时由 watch 加载；已经在第一页时主动加载，避免重复请求。 */
  function search() {
    if (page.value !== 1) page.value = 1
    else void load()
  }

  /** 所有写入共用互斥状态；成功后刷新，以服务端结果为准。 */
  async function mutate(action: () => Promise<void>) {
    if (busy.value) return
    busy.value = true
    error.value = ''
    try {
      await action()
    } catch (cause) {
      if (live) fail(cause)
    } finally {
      if (live) busy.value = false
    }
  }

  async function toggleStatus(item: AdminLibraryItem) {
    await mutate(async () => {
      await adminLibraryService.update(item.id, {
        status: item.status === 'published' ? 'draft' : 'published',
      })
      if (!live) return
      success.value = item.status === 'published' ? '已撤回此条目。' : '已发布到灵感中心。'
      await load()
    })
  }

  function edit(item: AdminLibraryItem) {
    selected.value = item
    draft.value = createLibraryEditDraft(item)
  }

  async function save() {
    const item = selected.value
    if (!item) return
    await mutate(async () => {
      await adminLibraryService.update(item.id, draft.value)
      if (!live) return
      selected.value = null
      success.value = '条目已保存。'
      await load()
    })
  }

  /** 读取本地规范化快照，不访问外部网站，也不执行提示词内容。 */
  async function importFile(event: Event) {
    const input = event.target as HTMLInputElement
    const file = input.files?.[0]
    input.value = ''
    if (!file || busy.value) return
    if (file.size > MAX_IMPORT_BYTES) {
      error.value = '请选择4MB以内的规范化JSON文件。'
      return
    }
    await mutate(async () => {
      const records = parseLibraryImport(await file.text())
      if (!live) return
      const result = await adminLibraryService.import(source.value, records)
      if (!live) return
      success.value = `导入完成：新增${result.inserted}条，更新${result.updated}条，均为待审核。`
      await load()
    })
  }

  watch([refreshToken, page, status], load, { immediate: true })
  onUnmounted(() => {
    live = false
    version++
  })
  return {
    data,
    loading,
    busy,
    error,
    success,
    query,
    status,
    page,
    source,
    selected,
    draft,
    load,
    search,
    toggleStatus,
    edit,
    save,
    importFile,
  }
}
