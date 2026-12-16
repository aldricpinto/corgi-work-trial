import { CancellationBreakdown, PremiumBreakdown } from "./PremiumBreakdown"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "./ui/sheet"
import type { Detail, Entry, Payment, Refund, PolicyEvent } from "../types"
import { money, posted, signed, title } from "../lib/format"

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between items-baseline gap-4 py-2">
      <dt className="muted">{label}</dt>
      <dd className="text-right font-medium break-words min-w-0">{value}</dd>
    </div>
  )
}

type Props = {
  entry: Entry
  payment?: Payment | Refund
  policy: Detail
  event?: PolicyEvent
  onClose: () => void
}

export function CalculationSheet({ entry, payment, policy, event, onClose }: Props) {
  const price = entry.calculation
  const coverage =
    event?.details.coverage_name ?? policy.coverages.find((c) => c.id === entry.coverage_id)?.name
  return (
    <Sheet
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
    >
      <SheetContent className="w-full sm:max-w-[530px] gap-0 overflow-y-auto">
        <SheetHeader className="px-6 py-5 border-b">
          <SheetTitle className="text-lg tracking-tight">Transaction details</SheetTitle>
          <SheetDescription>
            {policy.policy_number} · {policy.customer.business_name}
          </SheetDescription>
        </SheetHeader>
        <div className="p-6 space-y-6">
          <div>
            <p className="font-medium">{entry.description}</p>
            <p className="text-[30px] font-semibold tracking-tight my-1">{signed(entry.amount_cents)}</p>
            <p className="muted text-[13px]">Posted {posted(entry.created_at)}</p>
          </div>
          {event && "coverages" in event.details ? (
            <CancellationBreakdown price={event.details} />
          ) : (
            price && <PremiumBreakdown price={price} />
          )}
          <section className="border-t pt-5">
            <h2 className="mb-2">Posting record</h2>
            <dl>
              <Row label="Ledger entry" value={"#" + entry.posted_sequence} />
              {coverage && <Row label="Coverage" value={coverage} />}
              {price?.original_sequence && (
                <Row label="Original charge" value={"#" + price.original_sequence} />
              )}
              {payment && (
                <>
                  <Row label="Status" value={title(payment.status)} />
                  {"stripe_refund_id" in payment && payment.stripe_refund_id && (
                    <Row label="Stripe refund" value={payment.stripe_refund_id} />
                  )}
                  {"failure_reason" in payment && payment.failure_reason && (
                    <Row label="Failure reason" value={payment.failure_reason.replaceAll("_", " ")} />
                  )}
                  {payment.stripe_payment_intent_id && (
                    <Row label="Stripe payment" value={payment.stripe_payment_intent_id} />
                  )}
                  {payment.stripe_checkout_session_id && (
                    <Row label="Checkout session" value={payment.stripe_checkout_session_id} />
                  )}
                </>
              )}
              {event && <Row label="Recorded by" value={title(event.actor)} />}
              {event?.reason && <Row label="Reason" value={event.reason} />}
              {price?.balance_after_cents === undefined && (
                <Row label="Balance after posting" value={money(entry.running_balance_cents)} />
              )}
              {entry.quickbooks_reference && (
                <Row label="QuickBooks reference" value={entry.quickbooks_reference} />
              )}
              {entry.quickbooks_sync_status && (
                <Row label="QuickBooks" value={title(entry.quickbooks_sync_status)} />
              )}
            </dl>
          </section>
        </div>
      </SheetContent>
    </Sheet>
  )
}
