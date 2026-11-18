/** 常用画幅目录只描述比例与像素，不代表任何渠道已开通这些尺寸。 */
export const COMMON_IMAGE_SIZES = [
  { ratio: '1:1', size: '1024x1024' },
  { ratio: '2:3', size: '1024x1536' },
  { ratio: '3:2', size: '1536x1024' },
  { ratio: '3:4', size: '960x1280' },
  { ratio: '4:3', size: '1280x960' },
  { ratio: '4:5', size: '1024x1280' },
  { ratio: '5:4', size: '1280x1024' },
  { ratio: '9:16', size: '864x1536' },
  { ratio: '16:9', size: '1536x864' },
  { ratio: '21:9', size: '1792x768' },
] as const

export const MAX_MODEL_IMAGE_SIZES = 20

/** 新草稿优先由模型决定画幅；不支持自动尺寸的渠道沿用其首个已配置尺寸。 */
export function defaultImageSize(sizes: readonly string[]) {
  return sizes.includes('auto') ? 'auto' : sizes.find(isSelectableImageSize) || 'auto'
}

/** 影院宽幅沿用常见的 21:9 名称，实际像素与约分后的 7:3 完全一致。 */
export function imageRatio(size: string): string {
  const match = /^([1-9]\d*)x([1-9]\d*)$/.exec(size)
  if (!match) return size
  const width = Number(match[1])
  const height = Number(match[2])
  let divisor = width
  let remainder = height
  while (remainder) [divisor, remainder] = [remainder, divisor % remainder]
  const ratio = `${width / divisor}:${height / divisor}`
  return ratio === '7:3' ? '21:9' : ratio
}

/** 隐藏已下线的极端画幅，包括旧渠道配置中的其他同等比例分辨率。 */
export function isSelectableImageSize(size: string) {
  return !['1:3', '3:1'].includes(imageRatio(size))
}

/** 始终展示常用画幅，但候选像素仅来自管理员配置；额外保留所有自定义比例。 */
export function imageRatioChoices(configuredSizes: readonly string[]) {
  const ratios = new Set<string>(['auto', ...COMMON_IMAGE_SIZES.map((preset) => preset.ratio)])
  const sizes = configuredSizes.filter(isSelectableImageSize)
  sizes.forEach((size) => ratios.add(imageRatio(size)))
  return [...ratios].map((value) => ({
    value,
    sizes: sizes.filter((size) => imageRatio(size) === value),
  }))
}

/** 仅对已知支持灵活尺寸的 GPT Image 2 / 2.5 / 2.6 及其渠道后缀提供配置建议。 */
export function canSuggestCommonImageSizes(upstreamModel: string) {
  return /^gpt-image-2(?:\.(?:5|6))?(?:$|[-_])/i.test(upstreamModel)
}

/** 已知模型的配置建议可复用于发现、手动新增与显式补齐；不代表渠道权限。 */
export function suggestedImageSizeProfile(upstreamModel: string): string[] | null {
  return canSuggestCommonImageSizes(upstreamModel)
    ? ['auto', ...COMMON_IMAGE_SIZES.map((preset) => preset.size)]
    : null
}

/**
 * 显式追加配置草稿：保留原尺寸、不自动保存、不探测权限，也不改写未知模型。
 * 这些预设符合 OpenAI 图片生成文档的 16 倍数、1:3–3:1、像素及边长限制。
 */
export function appendCommonImageSizes(upstreamModel: string, currentSizes: readonly string[]) {
  const sizes = [...currentSizes]
  const missing = (suggestedImageSizeProfile(upstreamModel) || []).filter(
    (size) => !sizes.includes(size),
  )
  const additions = missing.slice(0, Math.max(0, MAX_MODEL_IMAGE_SIZES - sizes.length))
  sizes.push(...additions)
  return { sizes, added: additions.length, skipped: missing.length - additions.length }
}
