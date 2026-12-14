/**
 * 创作配方保存用例：组织草稿/历史任务参数，并按用户选择持久化临时参考图。
 * 文件上传与配方保存是两个请求；后一步失败时复用已上传素材，避免重试产生重复文件。
 */
import { computed, onScopeDispose, ref } from 'vue'
import type { DrawingOptions, Job } from '../../domain/types.ts'
import { MAX_PROMPT_LENGTH } from '../../domain/prompt.ts'
import type { StudioContext } from '../../studio.ts'
import { libraryService } from '../library/service.ts'

export function useRecipeSave(
  studio: StudioContext,
  selectedJob: () => Job | null | undefined,
  onSaved: () => void,
) {
  const { draft, models, session, handleUnauthorized } = studio
  const initialJob = selectedJob()
  const name = ref(initialJob ? initialJob.prompt.slice(0, 24) : draft.prompt.slice(0, 24))
  const keepReference = ref(true)
  const busy = ref(false)
  const error = ref('')
  // 打开弹窗时捕获文件；历史任务只有元数据，不能承诺恢复已清理的临时参考图。
  const references = initialJob ? [] : draft.references.map((reference) => ({ ...reference }))
  const referenceCount = references.length
  const assetIds = ref(references.map((reference) => reference.assetId || null))
  const missingAssetCount = computed(() => assetIds.value.filter((id) => !id).length)
  const requiresReference = computed(() =>
    selectedJob()
      ? !!selectedJob()?.has_reference
      : draft.templateRequiresReference || !!references.length,
  )
  let live = true
  onScopeDispose(() => {
    live = false
  })

  /** 历史模型可能已撤回，保留不可用标识供恢复配方时明确提示，不能默默冒充原模型。 */
  function recipeOptions(job: Job | null | undefined): DrawingOptions {
    if (!job)
      return {
        model: draft.model,
        size: draft.size,
        count: draft.count,
        quality: draft.quality,
        background: draft.background,
        output_format: draft.output_format,
        output_compression: draft.output_compression,
        complexity: draft.complexity,
        moderation: draft.moderation,
        input_fidelity: draft.input_fidelity,
      }
    const matched =
      models.value.find(
        (model) =>
          model.channel_id === job.channel_id &&
          model.upstream_model === job.upstream_model &&
          job.channel_id != null,
      ) ??
      (!job.channel_id
        ? models.value.find(
            (model) => model.upstream_model === job.upstream_model || model.name === job.model_name,
          )
        : undefined)
    return {
      model: matched ? String(matched.id) : `unavailable:${job.upstream_model || job.model_name}`,
      size: job.size,
      count: job.count,
      quality: job.quality ?? 'auto',
      background: job.background ?? 'auto',
      output_format: job.output_format ?? 'png',
      output_compression: job.output_compression ?? null,
      complexity: job.complexity ?? null,
      moderation: job.moderation ?? 'auto',
      input_fidelity: job.input_fidelity ?? null,
    }
  }

  async function save() {
    if (busy.value) return
    error.value = ''
    if (!name.value.trim()) {
      error.value = '请给配方起一个名字。'
      return
    }
    const job = selectedJob()
    const prompt = (job?.prompt ?? draft.prompt).trim()
    if (!prompt || prompt.length > MAX_PROMPT_LENGTH) {
      error.value = `请保存 1 到 ${MAX_PROMPT_LENGTH} 字符的提示词。`
      return
    }
    const owner = session.value.user?.username
    const version = studio.identityVersion()
    const active = () =>
      live && owner === session.value.user?.username && version === studio.identityVersion()
    const options = recipeOptions(job)
    const keep = keepReference.value
    const required = requiresReference.value
    const requiredCount = job
      ? (job.reference_count ?? Number(!!job.has_reference))
      : Math.max(draft.requiredReferenceCount, references.length, Number(required))
    const descriptions = draft.requiredReferenceCount
      ? Array.from(
          { length: requiredCount },
          (_, index) => draft.pendingReferenceDescriptions[index] || '',
        )
      : references.map(() => '')
    if (keep && references.length < requiredCount && !job) {
      error.value = '请先按原顺序补齐全部参考图，或取消保存参考图。'
      return
    }
    const templateId = job ? null : draft.libraryItemId
    const values = job ? {} : { ...draft.templateValues }
    busy.value = true
    try {
      if (keep) {
        for (const [index, reference] of references.entries()) {
          if (assetIds.value[index]) continue
          const asset = await libraryService.uploadAsset(
            reference.file,
            `${name.value.trim().slice(0, 85)} · 图${index + 1}`,
            'other',
          )
          if (!active()) return
          assetIds.value[index] = asset.id
          const current = draft.references.find(
            (item) => item.id === reference.id && item.file === reference.file,
          )
          if (current) current.assetId = asset.id
        }
      }
      if (!active()) return
      const ids = keep ? assetIds.value.map((id) => id!) : []
      await libraryService.saveRecipe({
        name: name.value.trim(),
        prompt,
        options,
        reference_asset_id: ids[0] ?? null,
        reference_asset_ids: ids,
        reference_descriptions: job
          ? Array.from({ length: requiredCount }, () => '')
          : descriptions,
        required_reference_count: requiredCount,
        requires_reference: required,
        template_id: templateId,
        values,
      })
      if (active()) onSaved()
    } catch (cause) {
      if (!active()) return
      handleUnauthorized(cause)
      if (live)
        error.value = `${assetIds.value.some(Boolean) ? '已上传的参考图会保留，重试无需重复上传。' : ''}${cause instanceof Error ? cause.message : '配方保存失败，请重试。'}`
    } finally {
      if (live) busy.value = false
    }
  }

  return { name, keepReference, busy, error, referenceCount, missingAssetCount, save }
}
