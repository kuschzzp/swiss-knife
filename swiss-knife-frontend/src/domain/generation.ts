/** 生图公共设置规则：四项画图参数固定开放，仅参考图能力仍由模型目录决定。 */
import type { DrawingOptions, Model, ModelVariant } from './types.ts'
import { imageRatio, isSelectableImageSize } from './imageSizes.ts'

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

export type SettingField = Exclude<keyof DrawingOptions, 'model'>

/** 只校验全站输入边界，不根据模型元数据灰掉或改写用户选择。 */
function validSetting(
  field: SettingField,
  value: DrawingOptions[SettingField],
  remaining: number | null = null,
) {
  switch (field) {
    case 'count':
      return (
        typeof value === 'number' &&
        Number.isInteger(value) &&
        value >= 1 &&
        value <= Math.min(10, remaining ?? 10)
      )
    case 'size':
      return (
        typeof value === 'string' &&
        (value === 'auto' || (/^[1-9]\d*x[1-9]\d*$/.test(value) && isSelectableImageSize(value)))
      )
    case 'quality':
      return ['auto', 'low', 'medium', 'high'].includes(String(value))
    case 'background':
      return ['auto', 'opaque', 'transparent'].includes(String(value))
  }
}

/** 公共参数符合全站边界且模型可以使用参考图即可提交；实际协议错误由服务端明确返回。 */
export function available(
  model: Model | undefined,
  values: DrawingOptions,
  hasReference: boolean | number,
) {
  return (
    variants(model).some((variant) => supportsReferences(variant, hasReference)) &&
    (['size', 'count', 'quality', 'background'] as SettingField[]).every((field) =>
      validSetting(field, values[field]),
    )
  )
}

/** 每次全站统一最多十张，只受账号剩余额度限制，不取模型的 max_images。 */
export function countLimit(
  _model: Model | undefined,
  _values: DrawingOptions,
  _hasReference: boolean | number,
  remaining: number | null = null,
) {
  return Math.max(0, Math.min(10, remaining ?? 10))
}

/** 仅修正非法的全站输入；合法参数不随模型、参考图或剩余额度变化而被重置。 */
export function normalizeOptions(
  _model: Model | undefined,
  values: DrawingOptions,
  _hasReference: boolean | number,
  _remaining: number | null = null,
): DrawingOptions {
  return {
    ...values,
    size: validSetting('size', values.size) ? values.size : 'auto',
    count: Math.max(1, Math.min(10, Number.isFinite(values.count) ? Math.floor(values.count) : 1)),
    quality: validSetting('quality', values.quality) ? values.quality : 'auto',
    background: validSetting('background', values.background) ? values.background : 'auto',
  }
}

/** 一次只修改用户点击的字段；其余参数保持原样，不触发跨字段或模型能力联动。 */
export function selectOption<K extends SettingField>(
  _model: Model | undefined,
  values: DrawingOptions,
  _hasReference: boolean | number,
  field: K,
  value: DrawingOptions[K],
  remaining: number | null = null,
): DrawingOptions | null {
  return validSetting(field, value, remaining) ? { ...values, [field]: value } : null
}

export const ratio = imageRatio
