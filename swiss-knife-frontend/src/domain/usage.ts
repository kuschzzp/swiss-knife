/** 上游用量展示：只读取常见 token 字段，未知结构仍给出明确提示而不报错。 */
const NUMBER_LABELS: Record<string, string> = {
  input_tokens: '输入',
  output_tokens: '输出',
  total_tokens: '合计',
  prompt_tokens: '输入',
  completion_tokens: '输出',
  promptTokenCount: '输入',
  candidatesTokenCount: '输出',
  totalTokenCount: '合计',
}

function count(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

export function usageSummary(usage: Record<string, unknown> | null | undefined): string {
  if (!usage) return ''
  const entries = Object.entries(usage)
  if (!entries.length) return ''
  const parts: string[] = []
  for (const [key, value] of entries) {
    const amount = count(value)
    if (amount === null) continue
    const label = NUMBER_LABELS[key]
    if (label) parts.push(`${label} ${amount.toLocaleString('zh-CN')}`)
  }
  if (parts.length) return `用量 ${parts.join(' · ')}`
  const numeric = entries.filter(([, value]) => count(value) !== null)
  if (numeric.length)
    return `用量 ${numeric
      .slice(0, 4)
      .map(([key, value]) => `${key} ${count(value)!.toLocaleString('zh-CN')}`)
      .join(' · ')}`
  return '用量已记录'
}
