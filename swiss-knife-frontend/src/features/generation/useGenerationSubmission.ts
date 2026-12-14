/**
 * 生图提交用例：校验草稿、维护幂等标识、提交任务并协调结果页。
 * 公共画图参数按原值提交，只校验全站输入、额度与参考图边界。
 */
import { ref } from 'vue'
import type { Ref } from 'vue'
import type { Router, RouteLocationNormalizedLoaded } from 'vue-router'
import { api, ApiError, requestId } from '../../api.ts'
import type { Job } from '../../domain/types.ts'
import { available } from '../../domain/generation.ts'
import type { StudioContext } from '../../studio.ts'
import { createSubmissionTracker } from './submission.ts'
import {
  referencePrompt,
  validateMaskMarkup,
  validateReferences,
  validateReferencePrompt,
} from './references.ts'

export function useGenerationSubmission(
  studio: StudioContext,
  route: RouteLocationNormalizedLoaded,
  router: Router,
  error: Ref<string>,
  focusPrompt: () => void,
) {
  const busy = ref(false)
  const submissions = createSubmissionTracker<File>(requestId)
  const {
    session,
    ready,
    draft,
    selectedModel,
    requireAccount,
    handleUnauthorized,
    upsertJob,
    refreshSession,
  } = studio

  /** 客户端校验只提供即时反馈；权限、配额与能力仍由服务端再次校验。 */
  function validate(): string {
    if (!referencePrompt(draft.prompt)) return '请输入图片提示词。'
    if (!selectedModel.value || !draft.size) return '请选择可用的模型和尺寸。'
    const referenceProblem = validateReferences(draft.references)
    if (referenceProblem) return referenceProblem
    const extraProblem = validateMaskMarkup(draft.mask, draft.markup)
    if (extraProblem) return extraProblem
    if ((draft.mask || draft.markup) && !draft.references.length)
      return '使用遮罩图或标记图前请先添加参考图。'
    try {
      validateReferencePrompt(draft.prompt)
    } catch (cause) {
      return (cause as Error).message
    }
    if (draft.references.length && !selectedModel.value.supports_reference)
      return '当前模型不支持参考图，请切换模型或移除参考图。'
    const remaining = session.value.quota?.remaining
    if (remaining !== null && remaining !== undefined && draft.count > remaining) {
      return '可用额度不足，请减少生成数量或前往个人中心兑换。'
    }
    if (!available(selectedModel.value, draft, draft.references.length))
      return '请检查生成数量、画图设置或参考图数量。'
    return ''
  }

  async function submit() {
    if (busy.value || !ready.value || !requireAccount()) return
    error.value = ''
    error.value = validate()
    if (error.value) {
      if (!draft.prompt.trim()) focusPrompt()
      return
    }

    const owner = session.value.user?.username
    const version = studio.identityVersion()
    const sameOwner = () =>
      owner === session.value.user?.username && version === studio.identityVersion()
    const fields = {
      prompt: referencePrompt(draft.prompt),
      model: draft.model,
      size: draft.size,
      count: String(draft.count),
      quality: draft.quality,
      background: draft.background,
      output_format: draft.output_format,
      moderation: draft.moderation,
      ...(draft.output_compression !== null
        ? { output_compression: String(draft.output_compression) }
        : {}),
      ...(draft.complexity ? { complexity: draft.complexity } : {}),
      ...(draft.input_fidelity ? { input_fidelity: draft.input_fidelity } : {}),
    }
    const body = new FormData()
    for (const [name, value] of Object.entries(fields)) body.append(name, value)
    const files = draft.references.map((reference) => reference.file)
    for (const file of files) body.append('references', file)
    if (draft.mask) body.append('mask', draft.mask)
    if (draft.markup) body.append('markup', draft.markup)
    body.append(
      'request_id',
      submissions.requestIdFor({ ...fields, identity: `${owner}:${version}` }, files),
    )
    busy.value = true
    try {
      const created = await api<Job>('jobs/', body)
      submissions.reset()
      // 请求结束前若切换账号，不能把原账号任务写进新账号的最近记录。
      if (!sameOwner()) return
      upsertJob(created)
      if (route.name === 'workspace')
        await router.push({ name: 'workspace', params: { id: created.id } })
      void refreshSession().catch(() => undefined)
    } catch (cause) {
      if (!sameOwner()) return
      // 网络错误可能发生在服务端已受理之后，保留标识以便安全重试。
      // 409 表示明确冲突，后续由用户调整或重新提交时使用新标识。
      if (cause instanceof ApiError && cause.status === 409) submissions.reset()
      handleUnauthorized(cause)
      error.value = (cause as Error).message
    } finally {
      busy.value = false
    }
  }

  return { busy, submit }
}
