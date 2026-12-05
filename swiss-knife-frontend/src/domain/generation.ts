/** 生图公共设置规则：四项画图参数固定开放，参考图与高级能力由模型目录决定。 */
import type {
  DrawingOptions,
  ImageBackground,
  ImageComplexity,
  ImageInputFidelity,
  ImageModeration,
  ImageOutputFormat,
  ImageQuality,
  Model,
  ModelVariant,
} from './types.ts'
import { imageRatio, isSelectableImageSize } from './imageSizes.ts'

const QUALITY_VALUES: ImageQuality[] = ['auto', 'low', 'medium', 'high', 'xhigh', 'max']
const BACKGROUND_VALUES: ImageBackground[] = ['auto', 'opaque', 'transparent']
const OUTPUT_FORMAT_VALUES: ImageOutputFormat[] = ['png', 'webp', 'jpeg']
const COMPLEXITY_VALUES: ImageComplexity[] = ['low', 'medium', 'high']
const MODERATION_VALUES: ImageModeration[] = ['auto', 'low']
const INPUT_FIDELITY_VALUES: ImageInputFidelity[] = ['high', 'low']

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
          output_formats: model.output_formats,
          supports_output_compression: model.supports_output_compression,
          complexity_options: model.complexity_options,
          moderation_options: model.moderation_options,
          supports_input_fidelity: model.supports_input_fidelity,
          supports_mask: model.supports_mask,
          supports_markup: model.supports_markup,
          supports_custom_size: model.supports_custom_size,
        },
      ]
}

/** 旧接口未公开张数时仅承诺一张；全站参考图上限为十六张。 */
function variantReferenceLimit(variant: ModelVariant) {
  if (!variant.supports_reference) return 0
  const limit = variant.max_references ?? 1
  return Number.isInteger(limit) ? Math.max(0, Math.min(16, limit)) : 0
}

export function referenceLimit(model?: Model) {
  return Math.max(0, ...variants(model).map(variantReferenceLimit))
}

/** 布尔参数保留旧调用约定；多图必须按真实数量验证同一个渠道。 */
export function supportsReferences(variant: ModelVariant, references: boolean | number) {
  const count = typeof references === 'boolean' ? Number(references) : references
  return Number.isInteger(count) && count >= 0 && count <= variantReferenceLimit(variant)
}

function outputFormats(variant: ModelVariant): ImageOutputFormat[] {
  return variant.output_formats?.length ? variant.output_formats : ['png']
}

export function supportsOutputFormat(model: Model | undefined, value: ImageOutputFormat) {
  return variants(model).some((variant) => outputFormats(variant).includes(value))
}

export function supportsCompression(model: Model | undefined) {
  return variants(model).some((variant) => variant.supports_output_compression)
}

export function supportsComplexity(model: Model | undefined, value: ImageComplexity) {
  return variants(model).some((variant) => variant.complexity_options?.includes(value))
}

export function supportsModeration(model: Model | undefined, value: ImageModeration) {
  return variants(model).some((variant) => variant.moderation_options?.includes(value))
}

export function supportsInputFidelity(model: Model | undefined) {
  return variants(model).some((variant) => variant.supports_input_fidelity)
}

export function supportsMask(model: Model | undefined) {
  return variants(model).some((variant) => variant.supports_mask)
}

export function supportsMarkup(model: Model | undefined) {
  return variants(model).some((variant) => variant.supports_markup)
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
      return QUALITY_VALUES.includes(value as ImageQuality)
    case 'background':
      return BACKGROUND_VALUES.includes(value as ImageBackground)
    case 'output_format':
      return OUTPUT_FORMAT_VALUES.includes(value as ImageOutputFormat)
    case 'output_compression':
      return (
        value === null ||
        (typeof value === 'number' && Number.isInteger(value) && value >= 0 && value <= 100)
      )
    case 'complexity':
      return value === null || COMPLEXITY_VALUES.includes(value as ImageComplexity)
    case 'moderation':
      return MODERATION_VALUES.includes(value as ImageModeration)
    case 'input_fidelity':
      return value === null || INPUT_FIDELITY_VALUES.includes(value as ImageInputFidelity)
  }
}

/** 组合约束：透明背景与压缩率都受输出格式限制。 */
function compatibleOptions(values: DrawingOptions) {
  if (values.background === 'transparent' && !['png', 'webp'].includes(values.output_format))
    return false
  if (values.output_compression !== null && !['webp', 'jpeg'].includes(values.output_format))
    return false
  return true
}

/** 公共参数符合全站边界且当前模型可以使用对应能力时才可提交。 */
export function available(
  model: Model | undefined,
  values: DrawingOptions,
  hasReference: boolean | number,
) {
  return (
    variants(model).some((variant) => {
      if (!supportsReferences(variant, hasReference)) return false
      if (!outputFormats(variant).includes(values.output_format)) return false
      if (values.output_compression !== null && !variant.supports_output_compression) return false
      if (values.complexity !== null && !variant.complexity_options?.includes(values.complexity))
        return false
      if (values.moderation !== 'auto' && !variant.moderation_options?.includes(values.moderation))
        return false
      if (values.input_fidelity !== null && !variant.supports_input_fidelity) return false
      return true
    }) &&
    (['size', 'count', 'quality', 'background'] as SettingField[]).every((field) =>
      validSetting(field, values[field]),
    ) &&
    compatibleOptions(values)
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
    output_format: validSetting('output_format', values.output_format)
      ? values.output_format
      : 'png',
    output_compression: validSetting('output_compression', values.output_compression)
      ? values.output_compression
      : null,
    complexity: validSetting('complexity', values.complexity) ? values.complexity : null,
    moderation: validSetting('moderation', values.moderation) ? values.moderation : 'auto',
    input_fidelity: validSetting('input_fidelity', values.input_fidelity)
      ? values.input_fidelity
      : null,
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
