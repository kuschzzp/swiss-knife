/** 有序参考图及共享校验。编号始终来自当前列表，避免删除后姿势说明指向旧图片。 */
import type { DraftReference } from '../../domain/types.ts'
import { MAX_PROMPT_LENGTH } from '../../domain/prompt.ts'

export const MAX_REFERENCES = 8
export const MAX_REFERENCE_BYTES = 10 * 1024 * 1024
export const MAX_REFERENCES_BYTES = 40 * 1024 * 1024

/** 仅允许私人素材图片接口及服务端发布的单个 UUID4 版本号。 */
export function safeAssetUrl(url: string): boolean {
  return /^\/api\/library\/assets\/[0-9a-f-]+\/image\/(?:\?v=[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})?$/i.test(
    url,
  )
}

export function validateReferences(references: readonly Pick<DraftReference, 'file'>[]): string {
  if (references.length > MAX_REFERENCES) return `最多添加 ${MAX_REFERENCES} 张参考图。`
  for (const { file } of references) {
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type))
      return '请选择 PNG、JPEG 或 WebP 图片。'
    if (!file.size || file.size > MAX_REFERENCE_BYTES) return '每张参考图需大于 0 且不超过 10 MB。'
  }
  if (
    references.reduce((bytes, reference) => bytes + reference.file.size, 0) > MAX_REFERENCES_BYTES
  )
    return '参考图总大小不能超过 40 MB。'
  return ''
}

export function referencePrompt(prompt: string, references: readonly DraftReference[]): string {
  const notes = references.flatMap((reference, index) =>
    reference.poseDescription
      ? [
          `图${index + 1}为姿势参考：${reference.poseDescription}。仅参考身体动作和构图，人物外观、服装与场景以文字描述为准。`,
        ]
      : [],
  )
  return [prompt.trim(), ...notes].filter(Boolean).join('\n\n')
}

export function validateReferencePrompt(
  prompt: string,
  references: readonly DraftReference[],
): void {
  if (referencePrompt(prompt, references).length > MAX_PROMPT_LENGTH)
    throw new Error('加入姿势说明后提示词过长，请精简内容。')
}
