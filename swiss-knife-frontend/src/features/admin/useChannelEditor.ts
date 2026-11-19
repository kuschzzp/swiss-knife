/** 渠道编辑事务：目录读取不创建渠道；直到点击保存才写入渠道与模型，密钥不持久化到浏览器。 */
import { computed, onUnmounted, ref, watch } from 'vue'
import { adminApi } from './service.ts'
import type {
  AdminChannel,
  AdminModel,
  CatalogModel,
  CatalogResponse,
  ChannelInput,
} from './types.ts'

/** 批量接口只接收可写字段，避免把目录标记和本地数据库编号混进写入请求。 */
export function modelPayload(row: CatalogModel) {
  return {
    upstream_model: row.upstream_model,
    name: row.name.trim(),
    sizes: row.sizes,
    max_images: row.max_images,
    supports_reference: row.supports_reference,
    quality_options: row.quality_options,
    background_options: row.background_options,
    enabled: row.enabled,
    is_default: row.enabled && row.is_default,
  }
}

export function useChannelEditor(item: AdminChannel | null, onSaved: () => void) {
  const draft = ref<ChannelInput>({
    name: item?.name ?? '',
    protocol: item?.protocol ?? 'openai',
    base_url: item?.base_url ?? '',
    api_key: '',
    reference_field: 'image',
    priority: item?.priority ?? 0,
    enabled: item?.enabled ?? true,
  })
  const rows = ref<CatalogModel[]>([])
  const loading = ref(false)
  const saving = ref(false)
  const error = ref('')
  const directoryError = ref('')
  const modelsChanged = ref(false)
  const selectedCount = computed(() => rows.value.filter((row) => row.enabled).length)
  let savedId = item?.id
  let live = true
  let requestVersion = 0

  // 切换地址或协议使正在读取的目录失效；保留明确选择的模型草稿，避免误清空操作。
  watch(
    () => [draft.value.protocol, draft.value.base_url, draft.value.api_key],
    () => {
      requestVersion++
      loading.value = false
      rows.value = rows.value.filter((row) => row.configured || row.enabled || row.manual)
      directoryError.value = ''
    },
  )

  async function loadConfigured() {
    if (!item) return
    const version = ++requestVersion
    loading.value = true
    try {
      const models = await adminApi<AdminModel[]>('models/')
      if (live && version === requestVersion)
        rows.value = models
          .filter((row) => row.channel_id === item.id)
          .map((row) => ({
            ...row,
            configured: true,
            missing: false,
            image_candidate: true,
          }))
    } catch (cause) {
      if (live && version === requestVersion)
        directoryError.value = cause instanceof Error ? cause.message : '读取已配置模型失败。'
    } finally {
      if (live && version === requestVersion) loading.value = false
    }
  }

  /** 草稿发现由后端处理认证与传输；响应丢弃前已经发生的编辑不会被旧请求覆盖。 */
  async function discover() {
    if (loading.value || saving.value) return
    if (!draft.value.base_url.trim()) {
      directoryError.value = '请先填写 API 地址。'
      return
    }
    const version = ++requestVersion
    loading.value = true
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
      for (const row of result.models)
        if (!current.has(row.upstream_model))
          current.set(row.upstream_model, {
            ...row,
            quality_options: row.quality_options ?? [],
            background_options: row.background_options ?? [],
          })
      rows.value = [...current.values()]
    } catch (cause) {
      if (live && version === requestVersion)
        directoryError.value =
          cause instanceof Error ? cause.message : '拉取目录失败，请检查地址与密钥。'
    } finally {
      if (live && version === requestVersion) loading.value = false
    }
  }

  /** 记录已经创建的编号；模型写入失败时重试更新同一渠道，避免重复创建。 */
  async function save() {
    if (saving.value || loading.value) return
    saving.value = true
    error.value = ''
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
      if (modelsChanged.value)
        await adminApi(`channels/${saved.id}/models/`, 'PUT', {
          models: rows.value
            .filter((row) => row.configured || row.manual || row.enabled)
            .map(modelPayload),
        })
      if (live) onSaved()
    } catch (cause) {
      if (live) error.value = cause instanceof Error ? cause.message : '保存失败，请重试。'
    } finally {
      if (live) saving.value = false
    }
  }
  onUnmounted(() => {
    live = false
    requestVersion++
    draft.value.api_key = ''
  })
  return {
    draft,
    rows,
    loading,
    saving,
    error,
    directoryError,
    modelsChanged,
    selectedCount,
    loadConfigured,
    discover,
    save,
  }
}
