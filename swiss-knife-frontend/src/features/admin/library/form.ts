/** 订阅编辑只复制可提交字段，不把数量、错误、同步租约等服务端状态写回。 */
import type { MaterialSource, SourceDraft } from './types'

export function createSourceDraft(item?: MaterialSource): SourceDraft {
  return {
    name: item?.name ?? '',
    url: item?.url ?? '',
    homepage: item?.homepage ?? '',
    enabled: item?.enabled ?? true,
    sync_interval_hours: item?.sync_interval_hours ?? 24,
  }
}
