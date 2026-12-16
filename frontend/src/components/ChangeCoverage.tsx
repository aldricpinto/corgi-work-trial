import { useEffect, useState, type FormEvent } from "react"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "./ui/sheet"
import { Button } from "./ui/button"
import { ErrorNotice } from "./Common"
import { CancellationBreakdown, PremiumBreakdown } from "./PremiumBreakdown"
import { post } from "../lib/api"
import { day, parseCents } from "../lib/format"
import type { ChangePreview, Coverage, Detail } from "../types"

type Props = {
  policy: Detail
  cancel: boolean
  coverage?: Coverage
  close: () => void
  saved: () => void
}

export function ChangeCoverage({ policy, cancel, coverage, close, saved }: Props) {
  const [name, setName] = useState("")
  const [amount, setAmount] = useState("")
  const [date, setDate] = useState(coverage?.effective_date ?? "")
  const [reason, setReason] = useState("")
  const [quote, setQuote] = useState<ChangePreview>()
  const [error, setError] = useState("")
  const [saving, setSaving] = useState(false)
  const [retry, setRetry] = useState(0)
  const needsReason = cancel || !!coverage
  const url = cancel
    ? "/policies/" + policy.id + "/cancellations"
    : coverage
      ? "/coverages/" + coverage.id + "/corrections"
      : "/policies/" + policy.id + "/endorsements"
  const cents = parseCents(amount)
  const ready = date && date !== coverage?.effective_date && (needsReason || (name.trim() && cents))
  const inputs = needsReason
    ? { effective_date: date }
    : { effective_date: date, coverage_name: name, full_term_premium_cents: cents }

  useEffect(() => {
    setQuote(undefined)
    setError("")
    if (!ready) return
    let active = true
    const timer = setTimeout(() => {
      post<ChangePreview>(url + "?preview=true", inputs)
        .then((value) => {
          if (active) setQuote(value)
        })
        .catch((err) => {
          if (active) setError(err.message)
        })
    }, 250)
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [url, name, amount, date, retry])

  async function confirm(event: FormEvent) {
    event.preventDefault()
    if (!quote || saving) return
    setSaving(true)
    try {
      await post(url, { ...inputs, ...(needsReason && { reason }), preview_token: quote.preview_token })
      saved()
    } catch (err) {
      setError((err as Error).message)
      setQuote(undefined)
      setSaving(false)
    }
  }

  return (
    <Sheet
      open
      onOpenChange={(open) => {
        if (!open && !saving) close()
      }}
    >
      <SheetContent className="w-full sm:max-w-[530px] gap-0">
        <SheetHeader className="px-6 py-5 border-b">
          <SheetTitle className="text-lg tracking-tight">
            {cancel ? "Cancel policy" : coverage ? "Correct effective date" : "Add coverage"}
          </SheetTitle>
          <SheetDescription>
            {policy.policy_number} · {coverage?.name ?? policy.customer.business_name}
          </SheetDescription>
        </SheetHeader>
        <form className="flex flex-col min-h-0 flex-1" onSubmit={confirm}>
          <div className="flex-1 overflow-y-auto px-5 py-5 sm:px-6 space-y-5">
            {cancel && (
              <p className="text-[13px] text-amber-900 bg-amber-50 p-3 rounded-lg">
                This ends all coverages. Once confirmed, you cannot make further coverage changes.
              </p>
            )}
            <fieldset disabled={saving} className="space-y-4">
              {!needsReason && (
                <label>
                  Coverage name
                  <input
                    required
                    maxLength={160}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Equipment coverage"
                  />
                </label>
              )}
              <div className={needsReason ? "" : "grid sm:grid-cols-2 gap-4"}>
                <label>
                  {cancel ? "First uncovered day" : coverage ? "New effective date" : "Effective date"}
                  <input type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
                </label>
                {!needsReason && (
                  <label>
                    Full-term premium (USD)
                    <input
                      required
                      inputMode="decimal"
                      value={amount}
                      onChange={(e) => setAmount(e.target.value)}
                      placeholder="0.00"
                    />
                  </label>
                )}
              </div>
              {needsReason && (
                <label>
                  {cancel ? "Reason for cancellation" : "Reason for correction"}
                  <input
                    required
                    maxLength={500}
                    placeholder={
                      cancel ? "Why is coverage ending?" : "Why did the effective date change?"
                    }
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                  />
                </label>
              )}
            </fieldset>
            <div className="border-t pt-5" aria-live="polite">
              {error ? (
                <div className="space-y-3">
                  <ErrorNotice message={error} />
                  <button className="link" type="button" onClick={() => setRetry(retry + 1)}>
                    Refresh preview
                  </button>
                </div>
              ) : quote ? (
                "coverages" in quote.calculation ? (
                  <CancellationBreakdown price={quote.calculation} />
                ) : (
                  <PremiumBreakdown price={quote.calculation} live />
                )
              ) : (
                <p className="muted text-[13px]">
                  {ready
                    ? "Calculating…"
                    : amount && !cents
                      ? "Use a positive premium with up to two decimal places."
                      : "Choose an effective date from " +
                        day(policy.start_date) +
                        " through " +
                        day(policy.end_date, -1) +
                        " to preview the change."}
                </p>
              )}
            </div>
            {quote?.pending_checkout && quote.calculation.adjustment_cents !== 0 && (
              <p className="rounded-lg bg-amber-50 text-amber-900 p-3 text-[13px]">
                Confirming will close the unpaid Checkout. A submitted payment must settle first.
              </p>
            )}
          </div>
          <div className="border-t flex gap-3 justify-end py-4 px-5">
            <Button type="button" disabled={saving} variant="outline" onClick={close}>
              {cancel ? "Go back" : "Cancel"}
            </Button>
            <Button disabled={!quote || saving || !!(needsReason && !reason.trim())}>
              {saving
                ? "Saving…"
                : cancel
                  ? "Confirm cancellation"
                  : coverage
                    ? "Confirm correction"
                    : "Confirm coverage"}
            </Button>
          </div>
        </form>
      </SheetContent>
    </Sheet>
  )
}
