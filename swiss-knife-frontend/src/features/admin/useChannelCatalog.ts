/** 渠道模型目录用例：发现目录、回退已保存配置、编辑协议能力并整体提交，界面不维护厂商协议分支。 */
import { computed, onUnmounted, ref } from 'vue'
import { adminApi } from './service.ts'
import { ApiError } from '../../shared/http.ts'
import { toastSuccess } from '../../shared/toasts.ts'
import type { AdminChannel, AdminModel, CatalogModel, CatalogResponse } from './types'
import {
  appendCommonImageSizes,
  canSuggestCommonImageSizes,
  suggestedImageSizeProfile,
  MAX_MODEL_IMAGE_SIZES,
} from '../../domain/imageSizes.ts'

export function useChannelCatalog(
  channel: AdminChannel,
  onSaved: () => void,
  onDeleted: () => void = () => undefined,
) {
  const rows = ref<CatalogModel[]>([])
  const query = ref('')
  const tab = ref<'configured' | 'remote'>('configured')
  const loading = ref(true)
  const savePending = ref(false)
  const deleting = ref(false)
  const saving = computed(() => savePending.value || deleting.value)
  const selectedDelete = ref<CatalogModel | null>(null)
  const deleteError = ref('')
  const error = ref('')
  const expanded = ref<string | null>(null)
  const editable = ref(false)
  const manualId = ref('')
  const sizeNotice = ref('')
  const limits = channel.capabilities
  let live = true
  const shown = computed(() =>
    rows.value.filter(
      (row) =>
        (tab.value === 'remote' || row.configured || row.manual || row.enabled) &&
        `${row.name} ${row.upstream_model}`
          .toLocaleLowerCase()
          .includes(query.value.trim().toLocaleLowerCase()),
    ),
  )
  const count = computed(() => rows.value.filter((row) => row.enabled).length)
  const available = computed(() => shown.value.filter((row) => !row.missing))
  const allShown = computed({
    get: () => available.value.length > 0 && available.value.every((row) => row.enabled),
    set: (value: boolean) => {
      available.value.forEach((row) => {
        row.enabled = value
      })
    },
  })

  /** 打开管理器先读本站配置；只有用户点击拉取时才请求上游目录。 */
  async function loadConfigured() {
    loading.value = true
    error.value = ''
    try {
      const saved = await adminApi<AdminModel[]>('models/')
      if (live)
        rows.value = saved
          .filter((row) => row.channel_id === channel.id)
          .map((row) => ({
            ...row,
            configured: true,
            missing: false,
            image_candidate: true,
          }))
    } catch (cause) {
      if (live) error.value = cause instanceof Error ? cause.message : '读取已配置模型失败。'
    } finally {
      if (live) {
        loading.value = false
        editable.value = true
      }
    }
  }

  /** 拉取失败时保留可见的已保存配置，明确标记来源为手动而非伪装发现成功。 */
  async function discover() {
    if (loading.value || saving.value || selectedDelete.value) return
    loading.value = true
    editable.value = false
    error.value = ''
    sizeNotice.value = ''
    try {
      const data = await adminApi<CatalogResponse>(`channels/${channel.id}/discover/`, 'POST', {})
      if (live) {
        // 重新拉取只补充候选，已改名、勾选和能力设置仍以当前草稿为准。
        const current = new Map(rows.value.map((row) => [row.upstream_model, row]))
        for (const row of data.models)
          if (!current.has(row.upstream_model))
            current.set(row.upstream_model, {
              ...row,
              quality_options: row.quality_options ?? [],
              background_options: row.background_options ?? [],
            })
        rows.value = [...current.values()]
        tab.value = 'remote'
        editable.value = true
      }
    } catch (cause) {
      if (live) {
        error.value = cause instanceof Error ? cause.message : '读取模型失败。'
        if (!rows.value.length)
          try {
            const saved = await adminApi<AdminModel[]>('models/')
            if (live) {
              rows.value = saved
                .filter((row) => row.channel_id === channel.id)
                .map((row) => ({ ...row, configured: true, missing: false, image_candidate: true }))
              editable.value = true
            }
          } catch {
            if (live) error.value += ' 已保存配置也未能读取，请重新加载后再编辑。'
          }
        editable.value = true
      }
    } finally {
      if (live) loading.value = false
    }
  }
  /** 手动录入只创建待配置项，不把未知模型默认为可生图或自动启用。 */
  function addManual() {
    if (!editable.value || saving.value || loading.value || selectedDelete.value) return
    const id = manualId.value.trim()
    if (!id || id.length > 150 || /[\s\x00-\x1f\x7f]/.test(id)) {
      error.value = '请填写不超过 150 字符且不含空格的上游模型 ID。'
      return
    }
    const existing = rows.value.find((row) => row.upstream_model === id)
    if (existing) {
      existing.missing = false
      if (!existing.configured) existing.manual = true
      expanded.value = id
    } else {
      rows.value.push({
        name: id.slice(0, 100),
        upstream_model: id,
        sizes: suggestedImageSizeProfile(id) || ['auto'],
        max_images: 1,
        supports_reference: false,
        quality_options: [],
        background_options: [],
        enabled: false,
        is_default: false,
        configured: false,
        manual: true,
        image_candidate: false,
        missing: false,
      })
      expanded.value = id
    }
    query.value = ''
    tab.value = 'configured'
    manualId.value = ''
    error.value = ''
  }
  /** 当前提交草稿只保留一个默认项；全站唯一性仍由后端事务保证。 */
  function setDefault(row: CatalogModel) {
    const selected = !row.is_default
    rows.value.forEach((item) => {
      item.is_default = item === row && selected
    })
    row.enabled = true
  }
  function changeSizes(row: CatalogModel, event: Event) {
    row.sizes = (event.target as HTMLInputElement).value
      .trim()
      .split(/[，,\s]+/)
      .filter(Boolean)
  }
  /** 仅修改当前渠道的未保存草稿，不自动启用模型或变更其他能力。 */
  function addCommonSizes(row: CatalogModel) {
    if (!editable.value || loading.value || saving.value || row.missing) return
    if (!canSuggestCommonImageSizes(row.upstream_model)) return
    const draft = appendCommonImageSizes(row.upstream_model, row.sizes)
    row.sizes = draft.sizes
    sizeNotice.value = `${row.upstream_model}：已向草稿追加 ${draft.added} 个常用尺寸，保留原有配置。${
      draft.skipped
        ? `受最多 ${MAX_MODEL_IMAGE_SIZES} 项限制，还有 ${draft.skipped} 项未追加。`
        : ''
    }此操作尚未保存，也不代表上游密钥已开通这些画幅；核对后请点击“保存启用模型”。`
  }
  const qualityChoices = [
    { value: 'low', label: '低' },
    { value: 'medium', label: '中' },
    { value: 'high', label: '高' },
  ] as const
  const backgroundChoices = [
    { value: 'opaque', label: '不透明' },
    { value: 'transparent', label: '透明' },
  ] as const
  function toggleQuality(row: CatalogModel, value: 'low' | 'medium' | 'high', selected: boolean) {
    row.quality_options = selected
      ? [...row.quality_options, value]
      : row.quality_options.filter((item) => item !== value)
  }
  function toggleBackground(row: CatalogModel, value: 'opaque' | 'transparent', selected: boolean) {
    row.background_options = selected
      ? [...row.background_options, value]
      : row.background_options.filter((item) => item !== value)
  }
  /** 删除只作用于本地配置；上游模型目录仍可能再次发现同一模型。 */
  function confirmDelete(row: CatalogModel) {
    if (saving.value || loading.value) return
    selectedDelete.value = row
    deleteError.value = ''
  }
  async function removeModel() {
    const row = selectedDelete.value
    if (!row || saving.value || loading.value) return
    deleteError.value = ''
    deleting.value = true
    try {
      if (row.configured) {
        if (!row.id) throw new Error('缺少模型配置编号，请重新拉取后再删除。')
        try {
          await adminApi(`models/${row.id}/`, 'DELETE')
        } catch (cause) {
          // 删除已成功但响应丢失、或另一窗口先删除时，404同样代表目标配置已不存在。
          if (!(cause instanceof ApiError && cause.status === 404)) throw cause
        }
      }
      if (!live) return
      rows.value = rows.value.filter((item) => item !== row)
      if (expanded.value === row.upstream_model) expanded.value = null
      selectedDelete.value = null
      toastSuccess(row.configured ? '已删除模型配置。' : '已移除模型草稿。')
      if (row.configured) onDeleted()
    } catch (cause) {
      if (live)
        deleteError.value = cause instanceof Error ? cause.message : '删除模型失败，请重试。'
    } finally {
      if (live) deleting.value = false
    }
  }
  /** 完整提交当前渠道配置，协议硬上限由后端再次校验，不能拼接多渠道能力。 */
  async function save() {
    if (saving.value || loading.value || !editable.value || selectedDelete.value) return
    error.value = ''
    // 未勾选的远程候选不是本地配置，保存时不能顺手创建；手动草稿属于明确保存意图。
    const submitted = rows.value.filter((row) => row.configured || row.enabled || row.manual)
    const invalid = submitted.find(
      (row) =>
        !row.name.trim() ||
        !row.sizes.length ||
        row.sizes.length > MAX_MODEL_IMAGE_SIZES ||
        new Set(row.sizes).size !== row.sizes.length ||
        row.sizes.some((size) => !/^(auto|[1-9]\d{0,4}x[1-9]\d{0,4})$/.test(size)) ||
        !Number.isInteger(row.max_images) ||
        row.max_images < 1 ||
        row.max_images > limits.max_images,
    )
    if (invalid) {
      error.value = `请检查 ${invalid.upstream_model} 的名称、尺寸和单次张数；尺寸最多 ${MAX_MODEL_IMAGE_SIZES} 项且不能重复。`
      expanded.value = invalid.upstream_model
      return
    }
    savePending.value = true
    try {
      await adminApi(`channels/${channel.id}/models/`, 'PUT', {
        models: submitted.map((row) => ({
          upstream_model: row.upstream_model,
          name: row.name.trim(),
          sizes: row.sizes,
          max_images: row.max_images,
          supports_reference: row.supports_reference,
          quality_options: row.quality_options,
          background_options: row.background_options,
          enabled: row.enabled,
          is_default: row.enabled && row.is_default,
        })),
      })
      if (live) onSaved()
    } catch (cause) {
      if (live) error.value = cause instanceof Error ? cause.message : '保存模型失败。'
    } finally {
      if (live) savePending.value = false
    }
  }

  onUnmounted(() => {
    live = false
  })
  return {
    rows,
    query,
    tab,
    loading,
    saving,
    deleting,
    selectedDelete,
    deleteError,
    error,
    expanded,
    sizeNotice,
    manualId,
    limits,
    editable,
    shown,
    count,
    allShown,
    discover,
    loadConfigured,
    addManual,
    setDefault,
    changeSizes,
    addCommonSizes,
    canSuggestCommonImageSizes,
    qualityChoices,
    backgroundChoices,
    toggleQuality,
    toggleBackground,
    confirmDelete,
    removeModel,
    save,
  }
}
