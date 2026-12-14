/** 管理同一会话中的渠道连接、模型草稿与配置删除。 */
import { computed, onUnmounted, ref, watch } from 'vue'
import { adminApi } from './service.ts'
import { toastSuccess } from '../../shared/toasts.ts'
import {
  MAX_MODEL_IMAGE_SIZES,
  canSuggestCommonImageSizes,
  suggestedImageSizeProfile,
} from '../../domain/imageSizes.ts'
import type {
  AdminChannel,
  AdminModel,
  CatalogModel,
  CatalogResponse,
  ChannelInput,
  ChannelProtocol,
  ProtocolCapabilities,
} from './types.ts'

export function modelSettingsError(row: CatalogModel, limits?: ProtocolCapabilities) {
  if (!row.name.trim()) return '请输入模型显示名称。'
  if (
    !row.sizes.length ||
    row.sizes.length > MAX_MODEL_IMAGE_SIZES ||
    new Set(row.sizes).size !== row.sizes.length ||
    row.sizes.some((size) => !/^(auto|[1-9]\d{0,4}x[1-9]\d{0,4})$/.test(size))
  )
    return `请填写 1 至 ${MAX_MODEL_IMAGE_SIZES} 个不重复的尺寸，例如 1024x1024 或 auto。`
  const maxImages = limits?.max_images ?? 10
  if (!Number.isInteger(row.max_images) || row.max_images < 1 || row.max_images > maxImages)
    return `单次最多张数须为 1 至 ${maxImages} 的整数。`
  const maxReferences = limits?.max_references ?? 16
  const configuredReferences = row.max_references ?? 0
  if (
    !Number.isInteger(configuredReferences) ||
    configuredReferences < 0 ||
    configuredReferences > maxReferences
  )
    return `参考图上限须为 0 至 ${maxReferences} 的整数，0 表示使用协议默认上限。`
  if (limits) {
    const unsupported =
      (row.supports_reference && !limits.reference) ||
      (row.quality_options ?? []).some((option) => !limits.quality_options.includes(option)) ||
      (row.background_options ?? []).some(
        (option) => !limits.background_options.includes(option),
      ) ||
      (row.output_formats ?? []).some((option) => !limits.output_formats.includes(option)) ||
      (row.supports_output_compression && !limits.output_compression) ||
      (row.complexity_options ?? []).some(
        (option) => !limits.complexity_options.includes(option),
      ) ||
      (row.moderation_options ?? []).some(
        (option) => !limits.moderation_options.includes(option),
      ) ||
      (row.supports_input_fidelity && !limits.input_fidelity) ||
      (row.supports_mask && !limits.mask) ||
      (row.supports_markup && !limits.markup) ||
      (row.supports_custom_size && !limits.custom_size)
    if (unsupported) return '请取消当前协议不支持的能力。'
  }
  return ''
}

/** 批量接口只接收可写字段，避免把目录标记和本地数据库编号混进写入请求。 */
function modelPayload(row: CatalogModel) {
  return {
    upstream_model: row.upstream_model,
    name: row.name.trim(),
    sizes: row.sizes,
    max_images: row.max_images,
    supports_reference: row.supports_reference,
    quality_options: row.quality_options ?? [],
    background_options: row.background_options ?? [],
    output_formats: row.output_formats ?? ['png'],
    supports_output_compression: row.supports_output_compression ?? false,
    complexity_options: row.complexity_options ?? [],
    moderation_options: row.moderation_options ?? [],
    supports_input_fidelity: row.supports_input_fidelity ?? false,
    supports_mask: row.supports_mask ?? false,
    supports_markup: row.supports_markup ?? false,
    supports_custom_size: row.supports_custom_size ?? false,
    max_references: row.max_references ?? 0,
    enabled: row.enabled,
    is_default: row.enabled && row.is_default,
  }
}

export function useChannelEditor(item: AdminChannel | null, onSaved: () => void) {
  const draft = ref<ChannelInput>({
    name: item?.name ?? '',
    display_name: item?.display_name ?? '',
    protocol: item?.protocol ?? 'openai',
    base_url: item?.base_url ?? '',
    api_key: '',
    reference_field: item?.reference_field ?? 'image',
    priority: item?.priority ?? 0,
    enabled: item?.enabled ?? true,
  })
  const rows = ref<CatalogModel[]>([])
  const configuredLoading = ref(false)
  const discovering = ref(false)
  const loading = computed(() => configuredLoading.value || discovering.value)
  const configuredError = ref('')
  const saving = ref(false)
  const selectedDelete = ref<CatalogModel | null>(null)
  const removedModels = new Map<string, CatalogModel>()
  const error = ref('')
  const directoryError = ref('')
  const protocols = ref<ChannelProtocol[]>([])
  const protocolsLoading = ref(false)
  const limits = computed(
    () =>
      protocols.value.find((entry) => entry.protocol === draft.value.protocol)?.capabilities ??
      (item?.protocol === draft.value.protocol ? item.capabilities : undefined),
  )
  const tab = ref<'configured' | 'remote'>('configured')
  const query = ref('')
  const manualId = ref('')
  const manualError = ref('')
  const advancedModel = ref<CatalogModel | null>(null)
  const modelsChanged = ref(false)
  const selectedCount = computed(() => rows.value.filter((row) => row.enabled).length)
  const shown = computed(() =>
    rows.value.filter(
      (row) =>
        (tab.value === 'remote' || row.configured || row.manual || row.enabled) &&
        `${row.name} ${row.upstream_model}`
          .toLocaleLowerCase()
          .includes(query.value.trim().toLocaleLowerCase()),
    ),
  )
  const available = computed(() => shown.value.filter((row) => !row.missing))
  const allShown = computed({
    get: () => available.value.length > 0 && available.value.every((row) => row.enabled),
    set: (value: boolean) => {
      available.value.forEach((row) => setEnabled(row, value))
    },
  })
  let savedId = item?.id
  let live = true
  let requestVersion = 0

  // 切换地址或协议使正在读取的目录失效；保留明确选择的模型草稿，避免误清空操作。
  watch(
    () => [draft.value.protocol, draft.value.base_url, draft.value.api_key],
    () => {
      requestVersion++
      discovering.value = false
      rows.value = rows.value.filter((row) => row.configured || row.enabled || row.manual)
      directoryError.value = ''
    },
  )

  async function loadConfigured() {
    if (!item || configuredLoading.value) return
    configuredLoading.value = true
    configuredError.value = ''
    try {
      const models = await adminApi<AdminModel[]>('models/')
      if (live)
        rows.value = models
          .filter((row) => row.channel_id === item.id)
          .map((row) => ({
            ...row,
            configured: true,
            missing: false,
            image_candidate: true,
          }))
    } catch (cause) {
      if (live)
        configuredError.value = cause instanceof Error ? cause.message : '读取已配置模型失败。'
    } finally {
      if (live) configuredLoading.value = false
    }
  }

  async function loadProtocols() {
    if (protocolsLoading.value) return
    protocolsLoading.value = true
    try {
      const options = await adminApi<ChannelProtocol[]>('channel-protocols/')
      if (!live) return
      protocols.value = options
      if (!draft.value.base_url)
        draft.value.base_url =
          options.find((entry) => entry.protocol === draft.value.protocol)?.base_url ?? ''
    } catch {
      // 自定义地址仍可填写，模型页可重试读取协议能力。
    } finally {
      if (live) protocolsLoading.value = false
    }
  }

  /** 草稿发现由后端处理认证与传输；响应丢弃前已经发生的编辑不会被旧请求覆盖。 */
  async function discover() {
    if (loading.value || saving.value || configuredError.value || selectedDelete.value) return
    if (!draft.value.base_url.trim()) {
      directoryError.value = '请先填写 API 地址。'
      return
    }
    const version = ++requestVersion
    discovering.value = true
    directoryError.value = ''
    try {
      const result = await adminApi<CatalogResponse>('channels/discover/', 'POST', {
        protocol: draft.value.protocol,
        base_url: draft.value.base_url.trim(),
        api_key: draft.value.api_key.trim(),
        ...(savedId ? { channel_id: savedId } : {}),
      })
      if (!live || version !== requestVersion) return
      const current = new Map(rows.value.map((row) => [row.upstream_model, row]))
      for (const row of result.models) {
        if (removedModels.has(row.upstream_model)) continue
        const existing = current.get(row.upstream_model)
        if (existing) existing.missing = row.missing && !existing.manual
        else
          current.set(row.upstream_model, {
            ...row,
            quality_options: row.quality_options ?? [],
            background_options: row.background_options ?? [],
            output_formats: row.output_formats ?? ['png'],
            supports_output_compression: row.supports_output_compression ?? false,
            complexity_options: row.complexity_options ?? [],
            moderation_options: row.moderation_options ?? [],
            supports_input_fidelity: row.supports_input_fidelity ?? false,
            supports_mask: row.supports_mask ?? false,
            supports_markup: row.supports_markup ?? false,
            supports_custom_size: row.supports_custom_size ?? false,
            max_references: row.max_references ?? 0,
          })
      }
      rows.value = [...current.values()]
    } catch (cause) {
      if (live && version === requestVersion)
        directoryError.value =
          cause instanceof Error ? cause.message : '拉取目录失败，请检查地址与密钥。'
    } finally {
      if (live && version === requestVersion) discovering.value = false
    }
  }

  function setEnabled(row: CatalogModel, enabled: boolean) {
    if (row.enabled === enabled) return
    row.enabled = enabled
    if (!enabled) row.is_default = false
    modelsChanged.value = true
  }

  function setDefault(row: CatalogModel) {
    const selected = !row.is_default
    rows.value.forEach((item) => {
      item.is_default = item === row && selected
    })
    if (selected) setEnabled(row, true)
    modelsChanged.value = true
  }

  function addManual() {
    const id = manualId.value.trim()
    if (!id || id.length > 150 || /[\s\x00-\x1f\x7f]/.test(id)) {
      manualError.value = '请输入不超过 150 字符且不含空格的上游模型 ID。'
      return
    }
    let row = rows.value.find((entry) => entry.upstream_model === id)
    if (!row && removedModels.has(id)) {
      row = removedModels.get(id)!
      removedModels.delete(id)
      rows.value.push(row)
    }
    if (row) {
      row.missing = false
      if (!row.configured) row.manual = true
    } else {
      const model: CatalogModel = {
        upstream_model: id,
        name: id.slice(0, 100),
        sizes: suggestedImageSizeProfile(id) ?? ['auto'],
        max_images: 1,
        supports_reference: false,
        quality_options: [],
        background_options: [],
        output_formats: ['png'],
        supports_output_compression: false,
        complexity_options: [],
        moderation_options: [],
        supports_input_fidelity: false,
        supports_mask: false,
        supports_markup: false,
        supports_custom_size: canSuggestCommonImageSizes(id),
        max_references: 0,
        enabled: false,
        is_default: false,
        configured: false,
        manual: true,
        missing: false,
        image_candidate: false,
      }
      rows.value.push(model)
      row = model
    }
    modelsChanged.value = true
    advancedModel.value = row
    tab.value = 'configured'
    query.value = ''
    manualId.value = ''
    manualError.value = ''
  }

  function applyModel(settings: CatalogModel) {
    const row = advancedModel.value
    if (!row) return
    Object.assign(row, settings)
    // 编辑候选即将它加入当前渠道的配置草稿，是否启用仍由列表复选框决定。
    if (!row.configured) row.manual = true
    modelsChanged.value = true
    advancedModel.value = null
  }

  function confirmDelete(row: CatalogModel) {
    if (saving.value || loading.value) return
    selectedDelete.value = row
  }

  /** 删除只改当前会话；保存时与其他模型改动一起交给批量接口提交。 */
  function removeModel() {
    const row = selectedDelete.value
    if (!row || saving.value || loading.value) return
    removedModels.set(row.upstream_model, row)
    rows.value = rows.value.filter((entry) => entry !== row)
    modelsChanged.value = true
    selectedDelete.value = null
    toastSuccess('已从当前草稿移除，保存渠道后生效。')
  }

  /** 记录已经创建的编号；模型写入失败时重试更新同一渠道，避免重复创建。 */
  async function save() {
    if (saving.value || loading.value || selectedDelete.value) return
    error.value = ''
    const submitted = rows.value.filter((row) => row.configured || row.manual || row.enabled)
    const deletedModelIds = [...removedModels.values()]
      .filter((row) => row.configured && row.id != null)
      .map((row) => row.id!)
    if (modelsChanged.value) {
      for (const row of submitted) {
        const message = modelSettingsError(row, limits.value)
        if (!message) continue
        error.value = `${row.name || row.upstream_model}：${message}`
        advancedModel.value = row
        return
      }
    }
    saving.value = true
    let channelSaved = false
    try {
      const saved = await adminApi<AdminChannel>(
        savedId ? `channels/${savedId}/` : 'channels/',
        savedId ? 'PUT' : 'POST',
        {
          ...draft.value,
          name: draft.value.name.trim(),
          base_url: draft.value.base_url.trim(),
          api_key: draft.value.api_key.trim(),
        },
      )
      savedId = saved.id
      channelSaved = true
      if (modelsChanged.value)
        await adminApi(`channels/${saved.id}/models/`, 'PUT', {
          models: submitted.map(modelPayload),
          deleted_model_ids: deletedModelIds,
        })
      if (live) onSaved()
    } catch (cause) {
      if (live) {
        const message = cause instanceof Error ? cause.message : '保存失败，请重试。'
        error.value = channelSaved ? `渠道已保存，模型配置保存失败。 ${message}` : message
      }
    } finally {
      if (live) saving.value = false
    }
  }
  onUnmounted(() => {
    live = false
    requestVersion++
    draft.value.api_key = ''
    removedModels.clear()
  })
  return {
    draft,
    rows,
    loading,
    discovering,
    saving,
    selectedDelete,
    error,
    directoryError,
    configuredError,
    protocols,
    protocolsLoading,
    limits,
    tab,
    query,
    manualId,
    manualError,
    advancedModel,
    modelsChanged,
    selectedCount,
    shown,
    available,
    allShown,
    loadConfigured,
    loadProtocols,
    discover,
    setEnabled,
    setDefault,
    addManual,
    applyModel,
    confirmDelete,
    removeModel,
    save,
  }
}
