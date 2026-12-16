import { Calculator } from "lucide-react"
import type { Calculation, Cancellation } from "../types"
import { day, money, signed } from "../lib/format"

function Price({ price, label }: { price: Calculation; label: string }) {
  return (
    <div className="p-3 sm:p-4 bg-slate-50">
      <p className="eyebrow">{label}</p>
      <p className="font-medium mt-1">{day(price.effective_date)}</p>
      <p className="muted text-xs mt-1">{price.covered_days} covered days</p>
      <p className="text-[13px] mt-3">
        {money(price.full_term_cents)} × {price.covered_days} ÷ {price.term_days}
      </p>
      <p className="text-lg font-semibold mt-1">{money(price.amount_cents)}</p>
    </div>
  )
}

export function PremiumBreakdown({ price, live = false }: { price: Calculation; live?: boolean }) {
  const previous = price.previous
  const delta = price.adjustment_cents ?? price.amount_cents
  const after = price.balance_after_cents
  return (
    <section className="space-y-3">
      <h2 className="flex gap-2 items-center">
        <Calculator className="text-primary" size={18} />
        {live ? "Live calculation" : "Premium calculation"}
      </h2>
      <p className="muted text-[13px]">
        {money(price.full_term_cents)} full-term premium · {price.term_days} days
        <br />
        {day(price.term_start)} to {day(price.term_end)} (exclusive)
      </p>
      <div className="rounded-lg border overflow-hidden">
        <div className={previous ? "grid grid-cols-2 divide-x" : ""}>
          {previous && <Price price={previous} label="Previous" />}
          <Price price={price} label={previous ? "Revised" : "Effective date"} />
        </div>
        <div className="flex justify-between gap-2 items-center p-4 bg-indigo-50 text-indigo-950 border-t">
          <div>
            <h3>
              {previous ? (delta < 0 ? "Premium credit" : "Premium adjustment") : "Premium charge"}
            </h3>
            {previous && (
              <p className="text-[13px] mt-1">
                {money(price.amount_cents)} − {money(previous.amount_cents)}
              </p>
            )}
          </div>
          <strong className="text-xl tracking-tight text-primary">{signed(delta)}</strong>
        </div>
      </div>
      <p className="muted text-xs leading-5">
        {previous
          ? "Each premium rounds to cents before subtraction. "
          : "The premium rounds once to the nearest cent. "}
        Half cents round up.
      </p>
      {price.balance_before_cents !== undefined && after !== undefined && (
        <div className="border-t pt-3 space-y-2">
          <div className="flex justify-between muted">
            <span>Balance before</span>
            <span>{money(price.balance_before_cents)}</span>
          </div>
          <div className="flex justify-between font-semibold">
            <span>{after < 0 ? "Credit before refund" : "Balance due after"}</span>
            <span>{money(Math.abs(after))}</span>
          </div>
          {after < 0 && (
            <p className="text-xs muted">
              {live
                ? "The remaining credit will be refunded through Stripe."
                : "See refund history for the settlement status."}
            </p>
          )}
        </div>
      )}
    </section>
  )
}

export function CancellationBreakdown({ price }: { price: Cancellation }) {
  return (
    <section className="space-y-3">
      <h2 className="flex items-center gap-2">
        <Calculator className="text-primary" size={18} />
        Cancellation calculation
      </h2>
      <p className="muted text-[13px]">
        Coverage stops before {day(price.cancellation_date)}. Each earned premium rounds to cents, half
        up.
      </p>
      <div className="rounded-lg border divide-y">
        {price.coverages.map((line) => (
          <div key={line.original_sequence} className="space-y-1 p-3 text-[13px]">
            <div className="flex justify-between gap-2">
              <strong className="break-all">{line.name}</strong>
              <span className="muted shrink-0">From {day(line.effective_date)}</span>
            </div>
            <p>
              Earned · {money(line.full_term_cents)} × {line.covered_days} ÷ {line.term_days} days ={" "}
              {money(line.amount_cents)}
            </p>
            <p className="muted">
              Credit · {money(line.billed_cents)} billed − {money(line.amount_cents)} ={" "}
              {money(line.unearned_cents)}
            </p>
          </div>
        ))}
      </div>
      <dl className="space-y-2">
        {Object.entries({
          "Earned premium": price.earned_cents,
          "Unearned premium": price.unearned_cents,
          "Balance before": price.balance_before_cents,
          "Credit applied to balance": price.offset_cents,
          "Remaining due": price.due_cents,
        }).map(([label, value]) => (
          <div className="flex justify-between" key={label}>
            <dt className="muted">{label}</dt>
            <dd>{money(value)}</dd>
          </div>
        ))}
        <div className="flex justify-between bg-indigo-50 text-primary rounded-lg p-3 font-semibold">
          <dt>Refund due at cancellation</dt>
          <dd>{money(price.refund_cents)}</dd>
        </div>
      </dl>
      {price.refund_cents > 0 && (
        <p className="text-xs muted">
          Stripe refunds go to the original payments, newest first. Only successful refunds post to the
          statement.
        </p>
      )}
    </section>
  )
}
