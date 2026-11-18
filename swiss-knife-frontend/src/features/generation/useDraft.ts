/**
 * 生成草稿聚合：管理提示词、参数与参考素材关联。
 * 模型切换统一归一化参数；页面与模板入口不再各自猜测模型支持的组合。
 */
import { computed, reactive, watch } from 'vue'
import type { Ref } from 'vue'
import type { ImageBackground, ImageQuality, Model, PromptTemplate } from '../../api.ts'
import type { DraftReference } from '../../domain/types.ts'
import { normalizeOptions, referenceLimit } from '../../domain/generation.ts'
import { defaultImageSize } from '../../domain/imageSizes.ts'
import { validateReferences, validateReferencePrompt } from './references.ts'

export function useDraft(models: Ref<Model[]>) {
  const draft = reactive({
    prompt: '',
    model: '',
    size: 'auto',
    count: 1,
    quality: 'auto' as ImageQuality,
    background: 'auto' as ImageBackground,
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

  /** 同时重置提示词、参数与素材元数据，用于新建创作和账号清理。 */
  function resetDraft() {
    Object.assign(draft, {
      prompt: '',
      model: models.value.length ? String(models.value[0].id) : '',
      size: defaultImageSize(models.value[0]?.sizes || []),
      count: 1,
      quality: 'auto',
      background: 'auto',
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
    if (template.requires_reference && !selectedModel.value?.supports_reference) {
      const model = models.value.find((model) => model.supports_reference)
      if (model) selectModel(String(model.id))
    }
  }

  /** 模型变化后统一收敛到实际可用的参数组合，避免界面显示无法提交的设置。 */
  function selectModel(id: string) {
    draft.model = id
    const { model, size, count, quality, background } = draft
    Object.assign(
      draft,
      normalizeOptions(
        selectedModel.value,
        { model, size, count, quality, background },
        draft.references.length,
      ),
    )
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
        poseDescription:
          item.poseDescription ||
          (recipeSlot === undefined ? undefined : draft.pendingReferenceDescriptions[recipeSlot]) ||
          undefined,
      }
    })
    validateReferencePrompt(draft.prompt, [...draft.references, ...references])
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
