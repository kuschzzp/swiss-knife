/** 配额的展示口径：零不是不限，已用/预留超出新上限时保留真实数值。 */
import type { AdminEvent } from './types.ts'

export function quotaSegments(limit: number, used: number, reserved: number) {
  if (limit <= 0) return { used: 0, reserved: 0 }
  const usedPercent = Math.min(100, (used / limit) * 100)
  return { used: usedPercent, reserved: Math.min(100 - usedPercent, (reserved / limit) * 100) }
}
export function quotaLabel(value: unknown) {
  return value === null ? '跟随默认' : `${value} 张 / 日`
}
export function eventSummary(event: AdminEvent) {
  if (event.action === 'quota.update')
    return `${quotaLabel(event.before.daily_limit)} → ${quotaLabel(event.after.daily_limit)}`
  if (event.action === 'policy.update')
    return `个人默认 ${event.before.daily_user_limit} → ${event.after.daily_user_limit} 张；全站 ${event.before.daily_site_limit} → ${event.after.daily_site_limit} 张`
  if (event.action === 'user.ban')
    return `已封禁，终止 ${event.after.canceled_queued ?? 0} 个排队任务`
  if (event.action === 'user.unban') return '已解除封禁，用户需重新登录'
  return '已重置密码，下次登录需修改密码'
}
