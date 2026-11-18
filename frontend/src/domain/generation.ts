/** 生图能力纯规则：一个参数组合必须由同一渠道完整支持，不能拼接多个渠道的能力上限。 */
import type { DrawingOptions, Model, ModelVariant } from './types.ts'
import { defaultImageSize, imageRatio, isSelectableImageSize } from './imageSizes.ts'

/** 兼容没有 variants 的旧接口表示，始终转换为可独立验证的渠道能力组合。 */
export function variants(model?: Model): ModelVariant[] {
  if (!model) return []
  return model.variants?.length
    ? model.variants
    : [
        {
          sizes: model.sizes,
          max_images: model.max_images,
          supports_reference: model.supports_reference,
          max_references: model.max_references,
          quality_options: model.quality_options || [],
          background_options: model.background_options || [],
        },
      ]
}

/** 旧接口未公开张数时仅承诺一张；全站参考图上限仍为八张。 */
function variantReferenceLimit(variant: ModelVariant) {
  if (!variant.supports_reference) return 0
  const limit = variant.max_references ?? 1
  return Number.isInteger(limit) ? Math.max(0, Math.min(8, limit)) : 0
}

export function referenceLimit(model?: Model) {
  return Math.max(0, ...variants(model).map(variantReferenceLimit))
}

/** 布尔参数保留旧调用约定；多图必须按真实数量验证同一个渠道。 */
export function supportsReferences(variant: ModelVariant, references: boolean | number) {
  const count = typeof references === 'boolean' ? Number(references) : references
  return Number.isInteger(count) && count >= 0 && count <= variantReferenceLimit(variant)
}

/** 验证单个渠道；omit 仅用于计算某一设置项的可选范围，不放宽其他参数。 */
export function supports(
  variant: ModelVariant,
  values: DrawingOptions,
  hasReference: boolean | number,
  omit?: keyof DrawingOptions,
) {
  return (
    supportsReferences(variant, hasReference) &&
    (omit === 'size' ||
      (isSelectableImageSize(values.size) && variant.sizes.includes(values.size))) &&
    (omit === 'count' ||
      (Number.isInteger(values.count) &&
        values.count >= 1 &&
        values.count <= variant.max_images)) &&
    (omit === 'quality' ||
      values.quality === 'auto' ||
      variant.quality_options.includes(values.quality)) &&
    (omit === 'background' ||
      values.background === 'auto' ||
      variant.background_options.includes(values.background))
  )
}

/** 只有至少一个渠道完整支持全部输入时，当前设置才可以提交。 */
export function available(
  model: Model | undefined,
  values: DrawingOptions,
  hasReference: boolean | number,
) {
  return variants(model).some((variant) => supports(variant, values, hasReference))
}

/** 在当前尺寸/质量/背景/参考图约束下，取可用渠道上限，再受账号剩余额度约束。 */
export function countLimit(
  model: Model | undefined,
  values: DrawingOptions,
  hasReference: boolean | number,
  remaining: number | null = null,
) {
  return Math.max(
    0,
    Math.min(
      remaining ?? 10,
      Math.max(
        0,
        ...variants(model)
          .filter((variant) => supports(variant, values, hasReference, 'count'))
          .map((variant) => variant.max_images),
      ),
    ),
  )
}

export type SettingField = Exclude<keyof DrawingOptions, 'model'>

/** 只在一个渠道内修正旧参数；自动质量/背景表示不向上游发送显式覆盖值。 */
function normalizeVariant(
  variant: ModelVariant,
  values: DrawingOptions,
  remaining: number | null,
): DrawingOptions {
  return {
    ...values,
    size:
      isSelectableImageSize(values.size) && variant.sizes.includes(values.size)
        ? values.size
        : defaultImageSize(variant.sizes),
    count: Math.max(
      1,
      Math.min(
        Number.isFinite(values.count) ? Math.floor(values.count) : 1,
        variant.max_images,
        remaining ?? 10,
        10,
      ),
    ),
    quality:
      values.quality === 'auto' || variant.quality_options.includes(values.quality)
        ? values.quality
        : 'auto',
    background:
      values.background === 'auto' || variant.background_options.includes(values.background)
        ? values.background
        : 'auto',
  }
}

/** 挑选改动字段最少的完整组合；相同分数保持渠道顺序，避免无谓重置用户设置。 */
function closest(values: DrawingOptions, candidates: DrawingOptions[]) {
  const fields: SettingField[] = ['size', 'count', 'quality', 'background']
  return candidates.reduce<DrawingOptions | null>((best, candidate) => {
    const changes = (item: DrawingOptions) =>
      fields.filter((field) => item[field] !== values[field]).length
    return !best || changes(candidate) < changes(best) ? candidate : best
  }, null)
}

/**
 * 交互选项与最终提交采用不同规则：用户指定的字段必须原样满足，其他字段允许联动修正。
 * 以前把其余字段全部锁定再判断，会令不同渠道的尺寸、质量、背景互相禁用，无法切换。
 * 每个候选仍完整来自单一渠道；额度为零时允许浏览设置，但数量选择与提交保持禁用。
 */
export function selectOption<K extends SettingField>(
  model: Model | undefined,
  values: DrawingOptions,
  hasReference: boolean | number,
  field: K,
  value: DrawingOptions[K],
  remaining: number | null = null,
): DrawingOptions | null {
  if (field === 'count' && Number(value) > (remaining ?? 10)) return null
  const requested = { ...values, [field]: value }
  return closest(
    values,
    variants(model)
      .filter((variant) => supportsReferences(variant, hasReference))
      .map((variant) => normalizeVariant(variant, requested, remaining))
      .filter(
        (candidate) => candidate[field] === value && available(model, candidate, hasReference),
      ),
  )
}

/** 优先保留仍可用的设置，否则选择改动最少的兼容渠道；不拼接跨渠道能力。 */
export function normalizeOptions(
  model: Model | undefined,
  values: DrawingOptions,
  hasReference: boolean | number,
  remaining: number | null = null,
): DrawingOptions {
  const next = { ...values }
  if (available(model, next, hasReference)) {
    next.count = Math.max(
      1,
      Math.min(next.count, countLimit(model, next, hasReference, remaining) || 1),
    )
    return next
  }
  const compatible = variants(model)
    .filter((variant) => supportsReferences(variant, hasReference))
    .map((variant) => normalizeVariant(variant, values, remaining))
    .filter((candidate) => available(model, candidate, hasReference))
  return (
    closest(values, compatible) || {
      ...next,
      size: 'auto',
      count: 1,
      quality: 'auto',
      background: 'auto',
    }
  )
}

export const ratio = imageRatio
