/** Element Plus 表单共用的字段规则；校验只返回文案，不触发浏览器原生提示。 */
import type { FormItemRule } from 'element-plus'

export interface StudioFormHandle {
  validate: (fields?: string | string[]) => Promise<boolean>
  clearValidate: (fields?: string | string[]) => void
}

export function fieldRule(check: (value: unknown) => string): FormItemRule {
  return {
    trigger: 'blur',
    validator: (_rule, value, callback) => {
      const message = check(value)
      callback(message ? new Error(message) : undefined)
    },
  }
}

export function textError(value: unknown, label: string, max = Infinity): string {
  const text = typeof value === 'string' ? value.trim() : ''
  if (!text) return `请输入${label}。`
  return text.length > max ? `${label}不能超过 ${max} 个字符。` : ''
}

export function integerError(value: unknown, label: string, min: number, max: number): string {
  return typeof value === 'number' && Number.isInteger(value) && value >= min && value <= max
    ? ''
    : `${label}须为 ${min} 至 ${max} 的整数。`
}

export function urlError(
  value: unknown,
  label: string,
  httpsOnly = false,
  optional = false,
): string {
  const text = typeof value === 'string' ? value.trim() : ''
  if (!text && optional) return ''
  try {
    const url = new URL(text)
    if (httpsOnly ? url.protocol === 'https:' : ['https:', 'http:'].includes(url.protocol))
      return ''
  } catch {
    // 与非 HTTP(S) 地址统一返回字段文案。
  }
  return `请输入有效的 ${httpsOnly ? 'HTTPS' : 'HTTP(S)'} ${label}。`
}

export function firstFormError(errors: unknown): string {
  if (errors && typeof errors === 'object') {
    for (const list of Object.values(errors)) {
      if (!Array.isArray(list)) continue
      for (const item of list) if (typeof item?.message === 'string') return item.message
    }
  }
  return '请检查表单中标记的字段。'
}
