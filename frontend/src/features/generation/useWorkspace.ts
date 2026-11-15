import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, ApiError, formatSize, requestId } from '../../api'
import type { DrawingOptions, Job, JobImage } from '../../api'
import { useStudio } from '../../studio'
import { available as optionsAvailable } from '../../domain/generation'

export function useWorkspace() {
  const route = useRoute()
  const router = useRouter()
  const {
    session, ready, jobs, models, modelsError, modelsLoading, railOpen, draft, selectedModel,
    selectModel, resetDraft, requireAccount, handleUnauthorized, upsertJob, loadModels, refreshSession,
  } = useStudio()

  const promptEditor = ref<{ focus: () => void } | null>(null)
  const referenceInput = ref<HTMLInputElement | null>(null)
  const referenceUrl = ref('')
  const selectedIndex = ref(0)
  const selectedId = computed(() => String(route.params.id || ''))
  const job = computed(() => session.value.user && jobs.value.find(item => item.id === selectedId.value))
  const image = computed(() => job.value ? job.value.images[selectedIndex.value] || job.value.images[0] : undefined)
  const preview = ref<JobImage | null>(null)
  const busy = ref(false)
  const detailLoading = ref(false)
  const detailError = ref('')
  const error = ref('')
  const dragActive = ref(false)
  const recent = computed(() => jobs.value.slice(0, 10))
  const needReference = computed(() => draft.templateRequiresReference && !draft.reference)
  const settingsOpen = ref(false)
  const qualityLabels = { auto: '自动质量', low: '低质量', medium: '中等质量', high: '高质量' }
  const backgroundLabels = { auto: '默认背景', opaque: '不透明背景', transparent: '透明背景' }
  const settingsSummary = computed(() => [
    draft.size ? formatSize(draft.size) : '自动比例',
    `${draft.count} 张`, qualityLabels[draft.quality], backgroundLabels[draft.background],
  ].join(' · '))
  function openSettings() {
    if (!busy.value && requireAccount()) settingsOpen.value = true
  }
  function applySettings(options: DrawingOptions) {
    Object.assign(draft, options)
    settingsOpen.value = false
  }
  let lastSubmission: { id: string; values: string; reference: File | null } | undefined

  watch(() => draft.reference, file => {
    if (referenceUrl.value) URL.revokeObjectURL(referenceUrl.value)
    referenceUrl.value = file ? URL.createObjectURL(file) : ''
  }, { immediate: true })

  watch([selectedId, () => session.value.user], async ([id, user], _, onCleanup) => {
    selectedIndex.value = 0
    detailError.value = ''
    detailLoading.value = false
    if (!id || !user || jobs.value.some(item => item.id === id)) return
    let ignored = false
    onCleanup(() => { ignored = true })
    detailLoading.value = true
    try {
      const detail = await api<Job>(`jobs/${encodeURIComponent(id)}/`)
      if (!ignored) upsertJob(detail)
    } catch (cause) {
      if (!ignored) {
        handleUnauthorized(cause)
        detailError.value = (cause as Error).message
      }
    } finally {
      if (!ignored) detailLoading.value = false
    }
  }, { immediate: true })

  onUnmounted(() => {
    if (referenceUrl.value) URL.revokeObjectURL(referenceUrl.value)
  })

  function setReference(file: File | undefined) {
    if (!file) return
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      error.value = '请选择 PNG、JPEG 或 WebP 图片。'
      return
    }
    if (file.size > 10 * 1024 * 1024) {
      error.value = '参考图不能超过 10 MB。'
      return
    }
    draft.reference = file
    const compatible = selectedModel.value?.supports_reference
      ? selectedModel.value
      : models.value.find(model => model.supports_reference)
    if (compatible) selectModel(String(compatible.id))
    error.value = ''
  }

  function referenceChanged(event: Event) {
    const input = event.target as HTMLInputElement
    setReference(input.files?.[0])
    input.value = ''
  }

  function dragReference(event: DragEvent) {
    if (!event.dataTransfer?.types.includes('Files')) return
    event.preventDefault()
    dragActive.value = !busy.value
  }

  function dropReference(event: DragEvent) {
    if (!event.dataTransfer?.types.includes('Files')) return
    event.preventDefault()
    dragActive.value = false
    if (!busy.value) setReference(event.dataTransfer.files[0])
  }

  async function newCreation() {
    resetDraft()
    error.value = ''
    lastSubmission = undefined
    await router.push({ name: 'workspace', params: { id: '' } })
    await nextTick()
    promptEditor.value?.focus()
  }

  function usePrompt(value: string) {
    draft.prompt = value
    draft.templateRequiresReference = false
    promptEditor.value?.focus()
  }

  async function submit() {
    if (busy.value || !ready.value || !requireAccount()) return
    error.value = ''
    const owner = session.value.user?.username
    const prompt = draft.prompt.trim()
    if (!prompt) {
      error.value = '请输入图片提示词。'
      promptEditor.value?.focus()
      return
    }
    if (!selectedModel.value || !draft.size) {
      error.value = '请选择可用的模型和尺寸。'
      return
    }
    if (needReference.value || (draft.reference && !selectedModel.value.supports_reference)) {
      error.value = needReference.value ? '请上传这份模板需要的参考图。' : '当前模型不支持参考图，请切换模型或移除参考图。'
      return
    }

    if (session.value.quota?.remaining !== null && session.value.quota?.remaining !== undefined && draft.count > session.value.quota.remaining) {
      error.value = '今日剩余额度不足，请在画图设置中减少生成数量。'
      return
    }
    if (!optionsAvailable(selectedModel.value, draft, !!draft.reference)) {
      error.value = '当前参数组合不可用，请重新调整画图设置。'
      return
    }

    const body = new FormData()
    const fields = { prompt, model: draft.model, size: draft.size, count: String(draft.count), quality: draft.quality, background: draft.background }
    const values = JSON.stringify(fields)
    if (lastSubmission?.values !== values || lastSubmission.reference !== draft.reference) {
      lastSubmission = { id: requestId(), values, reference: draft.reference }
    }
    for (const [name, value] of Object.entries(fields)) body.append(name, value)
    if (draft.reference) body.append('reference', draft.reference)
    body.append('request_id', lastSubmission.id)
    busy.value = true
    try {
      const created = await api<Job>('jobs/', body)
      lastSubmission = undefined
      if (owner !== session.value.user?.username) return
      upsertJob(created)
      if (route.name === 'workspace') await router.push({ name: 'workspace', params: { id: created.id } })
      void refreshSession().catch(() => undefined)
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 409) lastSubmission = undefined
      handleUnauthorized(cause)
      error.value = (cause as Error).message
    } finally {
      busy.value = false
    }
  }

  return { session, ready, models, modelsError, modelsLoading, railOpen, draft, selectedModel, requireAccount, loadModels, promptEditor, referenceInput, referenceUrl, selectedIndex, selectedId, job, image, preview, busy, detailLoading, detailError, error, dragActive, recent, needReference, settingsOpen, qualityLabels, backgroundLabels, settingsSummary, openSettings, applySettings, referenceChanged, dragReference, dropReference, newCreation, usePrompt, submit }
}
