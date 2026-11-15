/** Model capabilities are combinations supplied by one channel, never a cartesian product. */
import type { DrawingOptions, Model, ModelVariant } from './types.ts'
import { formatSize } from '../shared/formatters.ts'

export function variants(model?: Model): ModelVariant[] {
  if (!model) return []
  return model.variants?.length ? model.variants : [{
    sizes: model.sizes, max_images: model.max_images, supports_reference: model.supports_reference,
    quality_options: model.quality_options || [], background_options: model.background_options || [],
  }]
}

export function supports(variant: ModelVariant, values: DrawingOptions, hasReference: boolean, omit?: keyof DrawingOptions) {
  return (!hasReference || variant.supports_reference)
    && (omit === 'size' || variant.sizes.includes(values.size))
    && (omit === 'count' || (Number.isInteger(values.count) && values.count >= 1 && values.count <= variant.max_images))
    && (omit === 'quality' || values.quality === 'auto' || variant.quality_options.includes(values.quality))
    && (omit === 'background' || values.background === 'auto' || variant.background_options.includes(values.background))
}

export function available(model: Model | undefined, values: DrawingOptions, hasReference: boolean) {
  return variants(model).some(variant => supports(variant, values, hasReference))
}

export function countLimit(model: Model | undefined, values: DrawingOptions, hasReference: boolean, remaining: number | null = null) {
  return Math.max(0, Math.min(remaining ?? 10,
    Math.max(0, ...variants(model).filter(variant => supports(variant, values, hasReference, 'count')).map(variant => variant.max_images))))
}

export function normalizeOptions(model: Model | undefined, values: DrawingOptions, hasReference: boolean, remaining: number | null = null): DrawingOptions {
  const next = { ...values }
  if (available(model, next, hasReference)) {
    next.count = Math.max(1, Math.min(next.count, countLimit(model, next, hasReference, remaining) || 1))
    return next
  }
  const compatible = variants(model).filter(variant => !hasReference || variant.supports_reference)
  const first = compatible[0]
  next.size = first?.sizes.includes(next.size) ? next.size : first?.sizes[0] || ''
  next.quality = 'auto'
  next.background = 'auto'
  next.count = Math.max(1, Math.min(Number.isFinite(next.count) ? Math.floor(next.count) : 1, first?.max_images || 1, remaining ?? 10))
  return next
}

export const ratio = (size: string) => size === 'auto' ? 'auto' : formatSize(size).split(' · ')[0]
