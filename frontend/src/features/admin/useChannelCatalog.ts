/** 渠道模型目录用例：发现目录、回退已保存配置、编辑协议能力并整体提交，界面不维护厂商协议分支。 */
import { computed, onUnmounted, ref } from 'vue'
import { adminApi } from './service'
import type { AdminChannel, AdminModel, CatalogModel, CatalogResponse } from './types'
import {
  appendCommonImageSizes,
  canSuggestCommonImageSizes,
  suggestedImageSizeProfile,
  MAX_MODEL_IMAGE_SIZES,
} from '../../domain/imageSizes'

export function useChannelCatalog(channel: AdminChannel, onSaved: () => void) {
  const rows = ref<CatalogModel[]>([])
  const query = ref('')
  const loading = ref(true)
  const saving = ref(false)
  const error = ref('')
  const expanded = ref<string | null>(null)
  const notice = ref('')
  const source = ref<'remote' | 'builtin' | 'manual'>('manual')
  const editable = ref(false)
  const manualId = ref('')
  const sizeNotice = ref('')
  const limits = channel.capabilities
  let live = true
  const shown = computed(() =>
    rows.value.filter((row) =>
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

  /** 拉取失败时保留可见的已保存配置，明确标记来源为手动而非伪装发现成功。 */
  async function discover() {
    loading.value = true
    editable.value = false
    error.value = ''
    sizeNotice.value = ''
    try {
      const data = await adminApi<CatalogResponse>(`channels/${channel.id}/discover/`, 'POST', {})
      if (live) {
        rows.value = data.models.map((row) => ({
          ...row,
          quality_options: row.quality_options ?? [],
          background_options: row.background_options ?? [],
        }))
        source.value = data.source
        notice.value = data.notice
        editable.value = true
      }
    } catch (cause) {
      if (live) {
        error.value = cause instanceof Error ? cause.message : '读取模型失败。'
        try {
          const saved = await adminApi<AdminModel[]>('models/')
          if (live) {
            rows.value = saved
              .filter((row) => row.channel_id === channel.id)
              .map((row) => ({ ...row, configured: true, missing: false, image_candidate: true }))
            source.value = 'manual'
            notice.value = '上游目录不可用，当前显示已保存的配置；手动添加不会验证密钥或模型权限。'
            editable.value = true
          }
        } catch {
          if (live) error.value += ' 已保存配置也未能读取，请重新加载后再编辑。'
        }
      }
    } finally {
      if (live) loading.value = false
    }
  }
  /** 手动录入只创建待配置项，不把未知模型默认为可生图或自动启用。 */
  function addManual() {
    if (!editable.value) return
    const id = manualId.value.trim()
    if (!id || id.length > 150 || /[\s\x00-\x1f\x7f]/.test(id)) {
      error.value = '请填写不超过 150 字符且不含空格的上游模型 ID。'
      return
    }
    const existing = rows.value.find((row) => row.upstream_model === id)
    if (existing) {
      existing.missing = false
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
        image_candidate: false,
        missing: false,
      })
      expanded.value = id
    }
    query.value = ''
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
  /** 完整提交当前渠道配置，协议硬上限由后端再次校验，不能拼接多渠道能力。 */
  async function save() {
    if (saving.value || loading.value || !editable.value) return
    error.value = ''
    const invalid = rows.value.find(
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
    saving.value = true
    try {
      await adminApi(`channels/${channel.id}/models/`, 'PUT', {
        models: rows.value.map((row) => ({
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
      if (live) saving.value = false
    }
  }

  onUnmounted(() => {
    live = false
  })
  return {
    rows,
    query,
    loading,
    saving,
    error,
    expanded,
    notice,
    sizeNotice,
    source,
    manualId,
    limits,
    editable,
    shown,
    count,
    allShown,
    discover,
    addManual,
    setDefault,
    changeSizes,
    addCommonSizes,
    canSuggestCommonImageSizes,
    qualityChoices,
    backgroundChoices,
    toggleQuality,
    toggleBackground,
    save,
  }
}
