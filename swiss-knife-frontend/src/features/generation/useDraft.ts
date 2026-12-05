/**
 * 生成草稿聚合：管理提示词、参数与参考素材关联。
 * 模型切换只改变模型标识，四项公共画图参数始终保留用户选择。
 * 模型与四项参数写入浏览器记忆，刷新后仍然保留；提示词与参考图不持久化。
 */
import { computed, reactive, watch } from 'vue'
import type { Ref } from 'vue'
import type {
  ImageBackground,
  ImageComplexity,
  ImageInputFidelity,
  ImageModeration,
  ImageOutputFormat,
  ImageQuality,
  Model,
  PromptTemplate,
} from '../../api.ts'
import type { DrawingOptions, DraftReference } from '../../domain/types.ts'
import { referenceLimit } from '../../domain/generation.ts'
import { defaultImageSize, isSelectableImageSize } from '../../domain/imageSizes.ts'
import { validateReferences, validateReferencePrompt } from './references.ts'

/** 浏览器记忆键；只保存模型与四项公共画图参数。 */
const SETTINGS_KEY = 'yimo-drawing-settings'

/** 读取并校验浏览器记忆；任何字段非法都按缺失处理，交由默认值兜底。 */
function readSettings(): Partial<DrawingOptions> | null {
  try {
    const raw = localStorage.getItem(SETTINGS_KEY)
    if (!raw) return null
    const value = JSON.parse(raw) as Record<string, unknown>
    if (typeof value !== 'object' || value === null) return null
    const settings: Partial<DrawingOptions> = {}
    if (typeof value.model === 'string') settings.model = value.model
    if (
      typeof value.size === 'string' &&
      (value.size === 'auto' ||
        (/^[1-9]\d*x[1-9]\d*$/.test(value.size) && isSelectableImageSize(value.size)))
    )
      settings.size = value.size
    if (
      typeof value.count === 'number' &&
      Number.isInteger(value.count) &&
      value.count >= 1 &&
      value.count <= 10
    )
      settings.count = value.count
    if (['auto', 'low', 'medium', 'high', 'xhigh', 'max'].includes(value.quality as string))
      settings.quality = value.quality as ImageQuality
    if (['auto', 'opaque', 'transparent'].includes(value.background as string))
      settings.background = value.background as ImageBackground
    if (['png', 'webp', 'jpeg'].includes(value.output_format as string))
      settings.output_format = value.output_format as ImageOutputFormat
    if (
      value.output_compression === null ||
      (typeof value.output_compression === 'number' &&
        Number.isInteger(value.output_compression) &&
        value.output_compression >= 0 &&
        value.output_compression <= 100)
    )
      settings.output_compression = value.output_compression as number | null
    if (value.complexity === null || ['low', 'medium', 'high'].includes(value.complexity as string))
      settings.complexity = value.complexity as ImageComplexity | null
    if (['auto', 'low'].includes(value.moderation as string))
      settings.moderation = value.moderation as ImageModeration
    if (value.input_fidelity === null || ['high', 'low'].includes(value.input_fidelity as string))
      settings.input_fidelity = value.input_fidelity as ImageInputFidelity | null
    return settings
  } catch {
    return null
  }
}

export function useDraft(models: Ref<Model[]>) {
  const remembered = readSettings()
  const draft = reactive({
    prompt: '',
    model: remembered?.model ?? '',
    size: remembered?.size ?? defaultImageSize(),
    count: remembered?.count ?? 1,
    quality: (remembered?.quality ?? 'auto') as ImageQuality,
    background: (remembered?.background ?? 'auto') as ImageBackground,
    output_format: (remembered?.output_format ?? 'png') as ImageOutputFormat,
    output_compression: remembered?.output_compression ?? null,
    complexity: remembered?.complexity ?? null,
    moderation: (remembered?.moderation ?? 'auto') as ImageModeration,
    input_fidelity: remembered?.input_fidelity ?? null,
    mask: null as File | null,
    markup: null as File | null,
    references: [] as DraftReference[],
    // 旧入口可以读取首图；修改统一通过列表操作，避免两份状态互相同步。
    get reference(): File | null {
      return draft.references[0]?.file ?? null
    },
    get referenceAssetId(): string | null {
      return draft.references[0]?.assetId ?? null
    },
    editSource: null as { imageId: string; referenceId: string } | null,
    templateRequiresReference: false,
    requiredReferenceCount: 0,
    pendingReferenceDescriptions: [] as string[],
    libraryItemId: null as string | null,
    templateValues: {} as Record<string, string>,
    libraryNotice: '',
  })
  const selectedModel = computed(() =>
    models.value.find((model) => String(model.id) === draft.model),
  )

  let referenceSequence = 0
  let revision = 0
  watch(draft, () => revision++, { deep: true, flush: 'sync' })
  // 模型与四项参数变化即写入浏览器记忆；隐私模式等写入失败静默忽略，不影响功能。
  watch(
    () => [
      draft.model,
      draft.size,
      draft.count,
      draft.quality,
      draft.background,
      draft.output_format,
      draft.output_compression,
      draft.complexity,
      draft.moderation,
      draft.input_fidelity,
    ],
    ([
      model,
      size,
      count,
      quality,
      background,
      outputFormat,
      outputCompression,
      complexity,
      moderation,
      inputFidelity,
    ]) => {
      try {
        localStorage.setItem(
          SETTINGS_KEY,
          JSON.stringify({
            model,
            size,
            count,
            quality,
            background,
            output_format: outputFormat,
            output_compression: outputCompression,
            complexity,
            moderation,
            input_fidelity: inputFidelity,
          }),
        )
      } catch {
        /* 写入失败仅丢失记忆，不阻断创作流程。 */
      }
    },
  )
  // 编辑态绑定原图条目；追加辅助图片不解除编辑，只有原图被移除才解除。
  watch(
    () => draft.references.map((reference) => reference.id),
    (ids) => {
      if (draft.editSource && !ids.includes(draft.editSource.referenceId)) {
        draft.editSource = null
        draft.templateRequiresReference = false
      }
    },
    { flush: 'sync' },
  )
  // 遮罩/标记图依赖第一张参考图尺寸；参考图顺序或数量变化时要求重新选择。
  watch(
    () => draft.references.map((reference) => reference.id).join('|'),
    () => {
      draft.mask = null
      draft.markup = null
    },
    { flush: 'sync' },
  )

  /** 同时重置提示词、参数与素材元数据，用于新建创作和账号清理；画图设置回退到浏览器记忆。 */
  function resetDraft() {
    const remembered = readSettings()
    Object.assign(draft, {
      prompt: '',
      model: remembered?.model ?? (models.value.length ? String(models.value[0].id) : ''),
      size: remembered?.size ?? defaultImageSize(),
      count: remembered?.count ?? 1,
      quality: remembered?.quality ?? 'auto',
      background: remembered?.background ?? 'auto',
      output_format: remembered?.output_format ?? 'png',
      output_compression: remembered?.output_compression ?? null,
      complexity: remembered?.complexity ?? null,
      moderation: remembered?.moderation ?? 'auto',
      input_fidelity: remembered?.input_fidelity ?? null,
      mask: null,
      markup: null,
      references: [],
      editSource: null,
      templateRequiresReference: false,
      requiredReferenceCount: 0,
      pendingReferenceDescriptions: [],
      libraryItemId: null,
      templateValues: {},
      libraryNotice: '',
    })
  }

  /** 套用传统模板时解除参数化灵感来源，按需要选择支持参考图的模型。 */
  function applyTemplate(template: PromptTemplate) {
    draft.libraryItemId = null
    draft.templateValues = {}
    draft.libraryNotice = ''
    draft.prompt = template.prompt
    draft.templateRequiresReference = template.requires_reference
    draft.requiredReferenceCount = 0
    draft.pendingReferenceDescriptions = []
  }

  /** 模型、目录和参考图变化都不重新解释或覆盖四项公共参数。 */
  function selectModel(id: string) {
    draft.model = id
  }

  /** 添加前验证整批文件，失败不留下部分成功、顺序变化或模型变动。 */
  function appendReferences(items: Omit<DraftReference, 'id'>[]): DraftReference[] {
    if (!items.length) return []
    const problem = validateReferences([...draft.references, ...items])
    if (problem) throw new Error(problem)
    const occupied = new Set(draft.references.map((reference) => reference.recipeSlot))
    const references = items.map((item) => {
      let recipeSlot: number | undefined
      if (draft.requiredReferenceCount) {
        recipeSlot = Array.from({ length: draft.requiredReferenceCount }, (_, index) => index).find(
          (index) => !occupied.has(index),
        )
        if (recipeSlot !== undefined) occupied.add(recipeSlot)
      }
      return {
        ...item,
        id: `reference-${++referenceSequence}`,
        recipeSlot,
      }
    })
    validateReferencePrompt(draft.prompt)
    const count = draft.references.length + references.length
    const compatible =
      referenceLimit(selectedModel.value) >= count
        ? selectedModel.value
        : models.value.find((model) => referenceLimit(model) >= count)
    if (models.value.length && !compatible)
      throw new Error(`当前可用模型无法使用 ${count} 张参考图，请减少参考图。`)
    const combined = [...draft.references, ...references]
    if (draft.requiredReferenceCount)
      combined.sort((a, b) => (a.recipeSlot ?? Infinity) - (b.recipeSlot ?? Infinity))
    draft.references = combined
    if (draft.requiredReferenceCount && count >= draft.requiredReferenceCount) {
      draft.requiredReferenceCount = 0
      draft.pendingReferenceDescriptions = []
    }
    if (compatible) selectModel(String(compatible.id))
    return references
  }

  function removeReference(id: string) {
    draft.references = draft.references.filter((reference) => reference.id !== id)
    if (selectedModel.value) selectModel(draft.model)
  }

  return {
    draft,
    selectedModel,
    resetDraft,
    applyTemplate,
    selectModel,
    appendReferences,
    removeReference,
    revision: () => revision,
  }
}
