/** 来源列表、编辑草稿与删除确认分离，写入成功后以服务端结果刷新。 */
import { onUnmounted, ref, watch } from 'vue'
import { adminLibraryService } from './service'
import { toastSuccess } from '../../../shared/toasts'
import type { MaterialSource, SourceDraft } from './types'
import { createSourceDraft } from './form'

export function useMaterialSources(refreshToken: () => number, onError: (cause: unknown) => void) {
  const sources = ref<MaterialSource[]>([])
  const loading = ref(false),
    busy = ref(false),
    error = ref('')
  const editor = ref<{ id: string | null; draft: SourceDraft } | null>(null)
  const removing = ref<MaterialSource | null>(null)
  const syncing = ref(new Set<string>())
  let live = true
  let version = 0
  function fail(cause: unknown) {
    error.value = cause instanceof Error ? cause.message : '来源操作失败。'
    onError(cause)
  }
  async function load() {
    const request = ++version
    loading.value = true
    try {
      const next = await adminLibraryService.sources()
      if (live && request === version) sources.value = next.items
    } catch (cause) {
      if (live && request === version) fail(cause)
    } finally {
      if (live && request === version) loading.value = false
    }
  }
  function edit(item?: MaterialSource) {
    error.value = ''
    editor.value = { id: item?.id ?? null, draft: createSourceDraft(item) }
  }
  async function mutate(action: () => Promise<unknown>, message: string) {
    if (busy.value) return
    busy.value = true
    error.value = ''
    try {
      await action()
      if (!live) return
      toastSuccess(message)
      editor.value = null
      removing.value = null
      await load()
    } catch (cause) {
      if (live) fail(cause)
    } finally {
      if (live) busy.value = false
    }
  }
  function save() {
    const value = editor.value
    if (value)
      void mutate(() => adminLibraryService.saveSource(value.id, value.draft), '已保存素材来源。')
  }
  function toggle(item: MaterialSource) {
    void mutate(
      () =>
        adminLibraryService.saveSource(item.id, {
          ...createSourceDraft(item),
          enabled: !item.enabled,
        }),
      item.enabled ? '已关闭来源展示与同步。' : '已启用素材来源。',
    )
  }
  function remove() {
    const item = removing.value
    if (item) void mutate(() => adminLibraryService.deleteSource(item.id), '已删除素材来源。')
  }
  /** 同源互斥由前后端共同保证，一个来源同步时仍可操作其他来源。 */
  async function sync(item: MaterialSource) {
    if (syncing.value.has(item.id) || item.syncing || busy.value) return
    syncing.value.add(item.id)
    error.value = ''
    try {
      const result = await adminLibraryService.syncSource(item.id)
      if (!live) return
      toastSuccess(`同步完成：${result.total} 条，新增 ${result.inserted} 条。`)
    } catch (cause) {
      if (live) fail(cause)
    } finally {
      if (live) {
        syncing.value.delete(item.id)
        await load()
      }
    }
  }
  watch(refreshToken, load, { immediate: true })
  onUnmounted(() => {
    live = false
    version++
  })
  return {
    sources,
    loading,
    busy,
    error,
    editor,
    removing,
    syncing,
    load,
    edit,
    save,
    toggle,
    remove,
    sync,
  }
}
