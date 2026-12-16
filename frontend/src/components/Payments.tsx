import { useEffect, useState } from "react"
import { CircleCheck, CreditCard, ExternalLink } from "lucide-react"
import { post } from "../lib/api"
import { money, posted, title } from "../lib/format"
import { Button } from "./ui/button"
import { ErrorNotice } from "./Common"
import type { Payment, Refund } from "../types"

type Props = { url: string; balance: number; payments: Payment[]; refresh: () => void }

export function PayNow({ url, balance, payments, refresh }: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [returned] = useState(() => new URLSearchParams(location.search))
  const current = payments.find((p) => p.id === returned.get("attempt"))
  const pending = payments.find((p) => p.status === "pending")
  const [waiting, setWaiting] = useState(!!current && returned.get("checkout") === "return")
  const [notice, setNotice] = useState("")

  async function cancel(id: string) {
    setBusy(true)
    setError("")
    try {
      const result = await post<{ status: string }>(url + "/payments/" + id + "/cancel", {})
      if (result.status === "cancelled") setNotice("Checkout cancelled. Your balance is unchanged.")
      if (result.status === "pending") setWaiting(true)
      refresh()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    if (!current) return
    history.replaceState(null, "", location.pathname + location.hash)
    if (returned.get("checkout") === "cancel" && current.status === "pending") void cancel(current.id)
  }, [])

  // Only server-confirmed records can display success. Webhooks can arrive after the redirect.
  useEffect(() => {
    if (!waiting || !pending) return
    const poll = setInterval(refresh, 2000)
    const timeout = setTimeout(() => {
      setWaiting(false)
      setNotice("Confirmation is taking longer than usual. Check the status before retrying.")
    }, 20000)
    return () => {
      clearInterval(poll)
      clearTimeout(timeout)
    }
  }, [waiting, pending?.id, refresh])

  async function checkout() {
    setBusy(true)
    setError("")
    try {
      const result = await post<{ url: string }>(url + "/checkout", {})
      location.assign(result.url)
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
      refresh()
    }
  }

  const message =
    current?.status === "succeeded"
      ? "Payment confirmed by Stripe."
      : current?.status === "failed"
        ? "Payment failed. You can try again."
        : current?.status === "expired"
          ? "Checkout expired. Start a new payment."
          : waiting && pending
            ? "Waiting for confirmation from Stripe…"
            : notice
  return (
    <div className="mb-6 space-y-3">
      {error && <ErrorNotice message={error} />}
      {message && (
        <p role="status" className="muted">
          {message}
        </p>
      )}
      {balance > 0 ? (
        <div className="panel flex flex-wrap gap-4 items-center justify-between p-4 sm:px-6">
          <div className="flex gap-3 items-center">
            <span className="icon-box">
              <CreditCard size={18} />
            </span>
            <div>
              <h3>{pending ? "Payment pending" : "Pay outstanding balance"}</h3>
              <p className="muted text-xs mt-1">Stripe sandbox · Use a test card only</p>
            </div>
          </div>
          <div className="flex gap-2 flex-wrap">
            {pending && !waiting && (
              <Button variant="ghost" disabled={busy} onClick={refresh}>
                Check status
              </Button>
            )}
            {pending?.stripe_checkout_session_id && !waiting && (
              <Button variant="ghost" disabled={busy} onClick={() => cancel(pending.id)}>
                Cancel checkout
              </Button>
            )}
            <Button disabled={busy || (waiting && !!pending)} onClick={checkout}>
              {busy
                ? "Please wait…"
                : pending
                  ? waiting
                    ? "Confirming…"
                    : "Resume checkout"
                  : "Pay now"}
              <ExternalLink />
            </Button>
          </div>
        </div>
      ) : (
        balance === 0 && (
          <div className="flex gap-2 items-center rounded-lg p-4 bg-emerald-50 text-emerald-800">
            <CircleCheck size={18} />
            No outstanding balance
          </div>
        )
      )}
    </div>
  )
}

export function PaymentHistory({ payments }: { payments: Payment[] }) {
  return (
    <section className="panel">
      <h2 className="panel-head">Payment history</h2>
      {!payments.length && <p className="border-t p-5 muted">No payment attempts yet.</p>}
      {payments.map((payment) => (
        <div key={payment.id} className="border-t p-5 sm:px-6 space-y-2">
          <div className="flex flex-wrap gap-2 items-center">
            <span
              className={`tag ${payment.status === "succeeded" ? "bg-emerald-50 text-emerald-800" : ""}`}
            >
              {title(payment.status)}
            </span>
            <span className="muted text-xs">{posted(payment.updated_at)}</span>
            <strong className="ml-auto">{money(payment.amount_cents)}</strong>
          </div>
          {payment.failed_attempts.map((failure) => (
            <p key={failure.event} className="text-xs text-red-700">
              Failed attempt · {posted(failure.at)} · No payment posted
            </p>
          ))}
          <div className="muted text-xs break-all">
            {payment.stripe_payment_intent_id
              ? "Stripe payment · " + payment.stripe_payment_intent_id
              : payment.stripe_checkout_session_id
                ? "Checkout · …" + payment.stripe_checkout_session_id.slice(-12)
                : "Awaiting Stripe Checkout"}
          </div>
        </div>
      ))}
    </section>
  )
}

export function RefundHistory({
  refunds,
  broker,
  refresh,
}: {
  refunds: Refund[]
  broker: boolean
  refresh: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  async function retry(id: string) {
    setBusy(true)
    setError("")
    try {
      await post("/payments/" + id + "/retry-refund", {})
      refresh()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="panel">
      <h2 className="panel-head">Refund history</h2>
      {error && <ErrorNotice message={error} />}
      {refunds.map((r) => {
        const retried = refunds.some((other) => other.retry_of_id === r.id)
        return (
          <div key={r.id} className="border-t px-5 py-4 space-y-2">
            <div className="flex gap-3 items-center flex-wrap">
              <span
                className={
                  "tag " +
                  (r.status === "succeeded"
                    ? "bg-emerald-50 text-emerald-800"
                    : r.status === "pending"
                      ? "bg-amber-50 text-amber-900"
                      : "bg-red-50 text-red-700")
                }
              >
                {title(r.status)}
              </span>
              <span className="muted text-xs">
                {posted(r.updated_at)}
                {r.retry_of_id && " · Retry"}
                {retried && " · Retried"}
              </span>
              <strong className="ml-auto">{money(r.amount_cents)}</strong>
            </div>
            <p className="text-xs muted">
              Payment …{r.stripe_payment_intent_id?.slice(-8)}
              {r.stripe_refund_id && " · Refund …" + r.stripe_refund_id.slice(-8)}
            </p>
            {r.failure_reason && <p className="text-xs">{r.failure_reason.replaceAll("_", " ")}</p>}
            {broker && !retried && r.status !== "succeeded" && (
              <Button size="sm" variant="outline" disabled={busy} onClick={() => retry(r.id)}>
                {r.status === "pending" ? "Check refund status" : "Retry refund"}
              </Button>
            )}
          </div>
        )
      })}
    </section>
  )
}
