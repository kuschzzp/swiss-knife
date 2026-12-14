import type { BatchDelivery, CodeStatus, CreditEntry } from './types.ts'

export const codeStatusLabels: Record<CodeStatus, string> = {
  available: '未兑换',
  redeemed: '已兑换',
  expired: '已过期',
  revoked: '已作废',
}

/** 日期控件显示北京时间，避免管理员电脑时区改变截止时刻。 */
export function beijingInput(value: Date) {
  return new Date(value.getTime() + 8 * 3_600_000).toISOString().slice(0, 19).replace('T', ' ')
}
export function expiryIso(value: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(value)) return null
  const date = new Date(value.replace(' ', 'T') + '+08:00')
  return Number.isFinite(date.getTime()) && beijingInput(date) === value ? date.toISOString() : null
}
export function deliveryCsv(data: BatchDelivery) {
  const cell = (value: string | number) => {
    const text = String(value)
    return '"' + (/^\s*[=+@-]/.test(text) ? "'" : '') + text.replaceAll('"', '""') + '"'
  }
  return (
    '\uFEFF' +
    [
      ['兑换码', '可兑换张数', '兑换截止时间（北京时间）', '批次备注'],
      ...data.codes.map((code) => [
        code.code,
        code.amount,
        beijingInput(new Date(code.expires_at)),
        data.batch.note,
      ]),
    ]
      .map((row) => row.map(cell).join(','))
      .join('\r\n')
  )
}
export function creditEntryLabel(entry: CreditEntry) {
  if (entry.kind === 'redeem') return '兑换到账'
  if (entry.kind === 'reserve') return '任务预留'
  return entry.amount < 0 ? '任务结算' : '预留释放'
}
