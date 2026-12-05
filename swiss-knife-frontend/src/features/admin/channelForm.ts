/** 渠道连接的表单规则，密钥保留条件同时供字段与提交校验使用。 */
import { fieldRule, integerError, textError, urlError } from '../../shared/form.ts'
import type { AdminChannel, ChannelInput } from './types.ts'

export function channelKeyRequired(item: AdminChannel | null, draft: ChannelInput): boolean {
  if (!item?.has_api_key || item.protocol !== draft.protocol) return true
  try {
    return new URL(item.base_url).origin !== new URL(draft.base_url).origin
  } catch {
    return true
  }
}

export function channelFormRules(item: AdminChannel | null, draft: ChannelInput) {
  return {
    name: fieldRule((value) => textError(value, '渠道名称', 100)),
    base_url: fieldRule((value) => urlError(value, 'API 地址')),
    api_key: fieldRule((value) =>
      channelKeyRequired(item, draft) ? textError(value, 'API Key', 4096) : '',
    ),
    priority: fieldRule((value) => integerError(value, '路由优先级', -2147483648, 2147483647)),
  }
}
