/** 有序参考图及共享校验。编号始终来自当前列表。 */
import type { DraftReference } from '../../domain/types.ts'
import { MAX_PROMPT_LENGTH } from '../../domain/prompt.ts'

export const MAX_REFERENCES = 16
export const MAX_REFERENCE_BYTES = 50 * 1024 * 1024
export const MAX_REFERENCES_BYTES = 100 * 1024 * 1024
export const MAX_MASK_BYTES = 4 * 1024 * 1024
export const MAX_MARKUP_BYTES = 20 * 1024 * 1024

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
    if (!file.size || file.size > MAX_REFERENCE_BYTES) return '每张参考图需大于 0 且不超过 50 MB。'
  }
  if (
    references.reduce((bytes, reference) => bytes + reference.file.size, 0) > MAX_REFERENCES_BYTES
  )
    return '参考图总大小不能超过 100 MB。'
  return ''
}

/** 遮罩与标记图只做即时格式和大小检查，尺寸一致性仍由服务端最终校验。 */
export function validateMaskMarkup(
  mask: File | null | undefined,
  markup: File | null | undefined,
): string {
  if (mask && markup) return '遮罩图和标记图不能同时使用。'
  if (mask) {
    if (mask.type !== 'image/png') return '遮罩图必须是 PNG 图片。'
    if (!mask.size || mask.size > MAX_MASK_BYTES) return '遮罩图需大于 0 且不超过 4 MB。'
  }
  if (markup) {
    if (markup.type !== 'image/png') return '标记图必须是 PNG 图片。'
    if (!markup.size || markup.size > MAX_MARKUP_BYTES) return '标记图需大于 0 且不超过 20 MB。'
  }
  return ''
}

export function referencePrompt(prompt: string): string {
  return prompt.trim()
}

export function validateReferencePrompt(prompt: string): void {
  if (referencePrompt(prompt).length > MAX_PROMPT_LENGTH)
    throw new Error('提示词过长，请精简内容。')
}
