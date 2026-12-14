import type { Session } from '../../domain/types'

export interface Page<T> {
  items: T[]
  page: number
  page_size: number
  total: number
}
export type CodeStatus = 'available' | 'redeemed' | 'expired' | 'revoked'
export interface RedemptionCode {
  id: string
  batch_id: string
  note: string
  masked_code: string
  amount: number
  status: CodeStatus
  expires_at: string
  redeemed_by: string | null
  redeemed_at: string | null
  created_at: string
}
export interface RedemptionBatch {
  id: string
  note: string
  count: number
  amount: number
  expires_at: string
  created_at: string
}
export interface BatchDelivery {
  batch: RedemptionBatch
  codes: { id: string; code: string; amount: number; expires_at: string }[]
}
export interface CreditEntry {
  id: number
  kind: 'redeem' | 'reserve' | 'settle'
  amount: number
  reserved_change: number
  balance_after: number
  reserved_after: number
  created_at: string
}
export interface RedeemResult {
  amount: number
  redeemed_at: string
  already_redeemed: boolean
  session: Session
}
