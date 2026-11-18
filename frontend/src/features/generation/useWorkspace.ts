/**
 * 工作台页面的组合入口。
 *
 * 这里只组织草稿、详情、设置和各入口；网络提交、文件生命周期、素材转换等职责
 * 分别交给独立组合函数，页面保持原有公开接口与交互绑定。
 */
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { formatSize } from '../../shared/formatters.ts'
import type { DrawingOptions } from '../../domain/types.ts'
import { useStudio } from '../../studio.ts'
import { useGenerationSubmission } from './useGenerationSubmission.ts'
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
  const qualityLabels = { auto: '自动质量', low: '低质量', medium: '中等质量', high: '高质量' }
  const backgroundLabels = { auto: '默认背景', opaque: '不透明背景', transparent: '透明背景' }
  const settingsSummary = computed(() =>
    [
      draft.size ? formatSize(draft.size) : '自动比例',
      `${draft.count} 张`,
      qualityLabels[draft.quality],
      backgroundLabels[draft.background],
    ].join(' · '),
  )

  function openSettings() {
    if (!submission.busy.value && requireAccount()) settingsOpen.value = true
  }

  /** 设置弹窗在副本上编辑，只有确认时才覆盖共享草稿。 */
  function applySettings(options: DrawingOptions) {
    Object.assign(draft, options)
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
  }
}
