/**
 * 工作台页面的组合入口。
 *
 * 这里只组织草稿、详情、设置和各入口；网络提交、文件生命周期、素材转换等职责
 * 分别交给独立组合函数，页面保持原有公开接口与交互绑定。
 */
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { formatSize } from '../../shared/formatters.ts'
import type { DrawingOptions, Job } from '../../domain/types.ts'
import { useStudio } from '../../studio.ts'
import { useGenerationSubmission } from './useGenerationSubmission.ts'
import { useJobRetry } from './useJobRetry.ts'
import { useReferenceInput } from './useReferenceInput.ts'
import { useJobDetail } from './useJobDetail.ts'
import { useWorkspaceLibrary } from './useWorkspaceLibrary.ts'
import { useImageEdit } from './useImageEdit.ts'
import type { JobImage } from '../../domain/types.ts'

export function useWorkspace() {
  const route = useRoute()
  const router = useRouter()
  const studio = useStudio()
  const {
    session,
    ready,
    models,
    modelsError,
    modelsLoading,
    modelsLoaded,
    draft,
    selectedModel,
    requireAccount,
    loadModels,
  } = studio
  const promptEditor = ref<{ focus: () => void } | null>(null)
  const focusPrompt = () => promptEditor.value?.focus()
  // 函数ref明确接收子组件暴露接口，避免组合函数返回的ref只被字符串模板引用。
  const setPromptEditor = (element: unknown) => {
    promptEditor.value = element as { focus: () => void } | null
  }
  // 从历史页携图进入时，等待编辑器挂载后直接聚焦修改要求。
  watch(
    () => draft.editSource,
    async (source) => {
      if (source) {
        await nextTick()
        focusPrompt()
      }
    },
    { immediate: true },
  )
  const error = ref('')
  const submission = useGenerationSubmission(studio, route, router, error, focusPrompt)
  const references = useReferenceInput(studio, submission.busy, error)
  const detail = useJobDetail(studio, route)
  const edits = useImageEdit(
    studio,
    error,
    async () => {
      await router.push({ name: 'workspace', params: { id: detail.selectedId.value || undefined } })
      await nextTick()
      focusPrompt()
    },
    submission.busy,
  )
  function editImage(image: JobImage, confirmed = false) {
    detail.preview.value = null
    return edits.editImage(image, confirmed)
  }
  const library = useWorkspaceLibrary(studio, submission.busy, error)
  const needReference = computed(
    () =>
      (draft.templateRequiresReference && !draft.references.length) ||
      draft.references.length < draft.requiredReferenceCount,
  )
  const settingsOpen = ref(false)
  const qualityLabels = {
    auto: '自动质量',
    low: '低质量',
    medium: '中等质量',
    high: '高质量',
    xhigh: '超高',
    max: '最高',
  }
  const backgroundLabels = { auto: '默认背景', opaque: '不透明背景', transparent: '透明背景' }
  const settingsSummary = computed(() =>
    [
      draft.size ? formatSize(draft.size) : '自动比例',
      `${draft.count} 张`,
      qualityLabels[draft.quality],
      backgroundLabels[draft.background],
      draft.output_format.toUpperCase(),
      draft.complexity ? `规划${draft.complexity}` : '',
    ]
      .filter(Boolean)
      .join(' · '),
  )

  function openSettings() {
    if (!submission.busy.value && requireAccount()) settingsOpen.value = true
  }

  /** 设置弹窗在副本上编辑，只有确认时才覆盖共享草稿。 */
  function applySettings(options: DrawingOptions, mask: File | null, markup: File | null) {
    Object.assign(draft, options)
    draft.mask = mask
    draft.markup = markup
    settingsOpen.value = false
  }

  /** 从结果复用纯提示词时，解除模板字段关联，保留用户当前参考图选择。 */
  function usePrompt(value: string) {
    draft.prompt = value
    draft.templateRequiresReference = false
    draft.requiredReferenceCount = 0
    draft.pendingReferenceDescriptions = []
    draft.libraryItemId = null
    draft.templateValues = {}
    focusPrompt()
  }

  /** 仅旧记录参考图已清理时退回编辑；不能使用其他草稿的图片或偷偷更换原模型。 */
  async function restoreMissingReferences(previous: Job) {
    const originalModel = models.value.find(
      (model) => model.upstream_model === previous.upstream_model,
    )
    const referenceCount = Math.max(previous.reference_count || 0, previous.has_reference ? 1 : 0)
    Object.assign(draft, {
      prompt: previous.prompt,
      model: originalModel ? String(originalModel.id) : '',
      size: previous.size,
      count: previous.count,
      quality: previous.quality || 'auto',
      background: previous.background || 'auto',
      output_format: previous.output_format || 'png',
      output_compression: previous.output_compression ?? null,
      complexity: previous.complexity ?? null,
      moderation: previous.moderation || 'auto',
      input_fidelity: previous.input_fidelity ?? null,
      mask: null,
      markup: null,
      references: [],
      editSource: null,
      templateRequiresReference: referenceCount > 0,
      requiredReferenceCount: referenceCount,
      pendingReferenceDescriptions: [],
      libraryItemId: null,
      templateValues: {},
    })
    if (originalModel) studio.selectModel(String(originalModel.id))
    const settingsChanged =
      draft.size !== previous.size ||
      draft.count !== previous.count ||
      draft.quality !== (previous.quality || 'auto') ||
      draft.background !== (previous.background || 'auto') ||
      draft.output_format !== (previous.output_format || 'png') ||
      draft.output_compression !== (previous.output_compression ?? null) ||
      draft.complexity !== (previous.complexity ?? null) ||
      draft.moderation !== (previous.moderation || 'auto') ||
      draft.input_fidelity !== (previous.input_fidelity ?? null)
    draft.libraryNotice = [
      '原参考图已不可用，已恢复提示词和画图设置。可以直接生成，也可重新添加参考图。',
      referenceCount ? `如需还原参考效果，可按原顺序添加 ${referenceCount} 张参考图。` : '',
      !originalModel ? '原模型暂不可用，请检查当前模型。' : '',
      settingsChanged ? '部分原设置已按当前模型能力调整，请检查画图设置。' : '',
    ]
      .filter(Boolean)
      .join(' ')
    await nextTick()
    focusPrompt()
  }

  /** 清空创作：退出编辑、提示词回到空稿并收起结果面板；画图设置与用户参考图保留。 */
  async function clearCreation() {
    if (submission.busy.value || edits.editBusy.value) return
    if (draft.editSource) edits.leaveImageEdit()
    draft.prompt = ''
    draft.templateRequiresReference = false
    draft.requiredReferenceCount = 0
    draft.pendingReferenceDescriptions = []
    draft.libraryItemId = null
    draft.templateValues = {}
    draft.libraryNotice = ''
    error.value = ''
    detail.preview.value = null
    if (route.params.id) await router.replace({ name: 'workspace' })
    focusPrompt()
  }

  const retries = useJobRetry(studio, router, submission.busy, error, restoreMissingReferences)

  /** 一键重新生成原任务，直接提交原参数；不需要再到左侧点击一次生成。 */
  function regenerate() {
    const previous = detail.job.value
    if (!previous || !['failed', 'uncertain'].includes(previous.status) || edits.editBusy.value)
      return
    return retries.retry(previous)
  }

  return {
    ...library,
    ...references,
    ...detail,
    ...edits,
    editImage,
    busy: computed(() => submission.busy.value || edits.editBusy.value),
    submit: () => !edits.editBusy.value && submission.submit(),
    session,
    ready,
    models,
    modelsError,
    modelsLoading,
    modelsLoaded,
    draft,
    selectedModel,
    requireAccount,
    loadModels,
    promptEditor,
    setPromptEditor,
    error,
    needReference,
    settingsOpen,
    qualityLabels,
    backgroundLabels,
    settingsSummary,
    openSettings,
    applySettings,
    usePrompt,
    clearCreation,
    regenerate,
  }
}
