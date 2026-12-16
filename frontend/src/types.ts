export type Role = "broker" | "policyholder"
export type Customer = { id: string; business_name: string; email: string }
export type Policy = {
  id: string
  policy_number: string
  start_date: string
  end_date: string
  cancelled_effective_date: string | null
  customer: Customer
  status: "active" | "upcoming" | "expired" | "cancelled"
  balance_cents: number
  net_paid_cents: number
  net_premium_cents: number
}
export type Coverage = {
  id: string
  name: string
  effective_date: string
  full_term_premium_cents: number
}
export type Detail = Policy & { coverages: Coverage[] }
export type Calculation = {
  effective_date: string
  term_start: string
  term_end: string
  full_term_cents: number
  covered_days: number
  term_days: number
  amount_cents: number
  rounding: string
  previous?: Calculation | null
  adjustment_cents?: number
  balance_before_cents?: number
  balance_after_cents?: number
  original_sequence?: number
}
export type Entry = {
  id: string
  description: string
  created_at: string
  entry_type: string
  coverage_id?: string
  policy_event_id?: string
  original_entry_id?: string
  payment_operation_id?: string
  posted_sequence: number
  amount_cents: number
  running_balance_cents: number
  calculation?: Calculation
  quickbooks_sync_status?: string
  quickbooks_reference?: string
}
export type Statement = { quickbooks_customer_id?: string; balance_cents: number; entries: Entry[] }
export type PolicyEvent = {
  id: string
  event_type: string
  created_at: string
  effective_date: string
  details: (Cancellation | {}) & {
    coverage_name?: string
    end_date?: string
    previous_effective_date?: string
    adjustment_cents?: number
  }
  actor: string
  reason?: string
}

export type Payment = {
  id: string
  amount_cents: number
  status: "pending" | "succeeded" | "cancelled" | "failed" | "expired"
  created_at: string
  updated_at: string
  stripe_checkout_session_id: string | null
  stripe_payment_intent_id: string | null
  failed_attempts: { event: string; intent: string; at: string }[]
}

export type ChangePreview = {
  preview_token: string
  pending_checkout: boolean
  calculation: Calculation | Cancellation
}

export type Refund = Payment & {
  stripe_refund_id: string | null
  retry_of_id: string | null
  failure_reason: string | null
}

export type Cancellation = {
  cancellation_date: string
  coverages: (Calculation & { name: string; billed_cents: number; unearned_cents: number })[]
  adjustment_cents: number
  earned_cents: number
  unearned_cents: number
  balance_before_cents: number
  offset_cents: number
  refund_cents: number
  due_cents: number
}
