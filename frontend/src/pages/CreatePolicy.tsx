import { useState, type FormEvent } from "react"
import { ArrowRight, ShieldCheck } from "lucide-react"
import { api, post, useLoad } from "../lib/api"
import { money, day, parseCents } from "../lib/format"
import { Back, ErrorNotice, LoadState } from "../components/Common"
import { Button } from "../components/ui/button"
import type { Customer, Detail } from "../types"

const businessDate = new Intl.DateTimeFormat("sv-SE", { timeZone: "America/New_York" })

function anniversary(start: string) {
  if (!start) return ""
  const date = new Date(start)
  date.setUTCFullYear(date.getUTCFullYear() + 1)
  // February 29 rolls into March in a non-leap year. Use February's last day.
  if (start.endsWith("-02-29")) date.setUTCDate(0)
  return date.toISOString().slice(0, 10)
}

export default function CreatePolicy() {
  type BrokerCustomer = Customer & { quickbooks_customer_id?: string }
  const result = useLoad(() => api<BrokerCustomer[]>("/customers"))
  const [selection, setSelection] = useState("")
  const [created, setCreated] = useState<BrokerCustomer>()
  const today = businessDate.format()
  const [start, setStart] = useState(today)
  const [end, setEnd] = useState(() => anniversary(today))
  const minEnd = start ? new Date(Date.parse(start) + 86_400_000).toISOString().slice(0, 10) : ""
  const [amount, setAmount] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [key] = useState(() => crypto.randomUUID())
  if (!result.data) return <LoadState {...result} />
  const customers = created ? [created, ...result.data] : result.data
  const customerId = customers.length ? selection : "new"
  const selected = customers.find((c) => c.id === customerId)
  async function syncCustomer() {
    setBusy(true)
    setError("")
    try {
      await post("/customers/" + customerId + "/sync", {})
      setCreated(undefined)
      result.refresh()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const cents = parseCents(amount)
  const validTerm = start >= today && end > start

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (start < businessDate.format()) return setError("Start date must be today or later (New York time).")
    if (!validTerm) return setError("End date must be after the start date.")
    if (!cents) return setError("Use a positive dollar amount with up to two decimal places.")
    const form = new FormData(event.currentTarget)
    setBusy(true)
    setError("")
    try {
      let id = customerId
      if (id === "new") {
        const customer = await post<Customer>("/customers", {
          business_name: form.get("business"),
          email: form.get("email"),
        })
        setCreated(customer)
        setSelection(customer.id)
        id = customer.id
      }
      const policy = await post<Detail>(
        "/policies",
        {
          customer_id: id,
          coverage_name: form.get("coverage"),
          start_date: start,
          end_date: end,
          full_term_premium_cents: cents,
        },
        key,
      )
      sessionStorage.setItem("issued", policy.id)
      location.hash = "/policies/" + policy.id
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="max-w-3xl mx-auto">
      <Back />
      <h1>New policy</h1>
      <form className="my-6 space-y-5" onSubmit={submit} onChange={() => setError("")}>
        <fieldset disabled={busy} className="panel p-5 sm:p-7 space-y-5">
          <h2>Customer</h2>
          <label>
            Insured business
            <select required value={customerId} onChange={(e) => setSelection(e.target.value)}>
              <option value="" disabled>
                Select a customer
              </option>
              <option value="new">＋ Create new customer</option>
              {customers.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.business_name} · {c.email}
                </option>
              ))}
            </select>
          </label>
          {selected && (
            <p className="text-xs muted">
              {selected.quickbooks_customer_id ? (
                "QuickBooks customer " + selected.quickbooks_customer_id
              ) : (
                <>
                  QuickBooks will sync on issuance.{" "}
                  <button type="button" className="link" onClick={syncCustomer}>
                    Sync customer now
                  </button>
                </>
              )}
            </p>
          )}
          {customerId === "new" && (
            <div className="grid sm:grid-cols-2 gap-4">
              <label>
                Business name
                <input
                  name="business"
                  required
                  maxLength={160}
                  pattern=".*\S.*"
                  autoComplete="organization"
                />
              </label>
              <label>
                Email
                <input name="email" type="email" required autoComplete="email" />
              </label>
            </div>
          )}
          {created && (
            <p role="status" className="text-emerald-700">
              {created.business_name} has been saved.
            </p>
          )}
          <h2 className="pt-6 border-t">Coverage</h2>
          <label>
            Coverage name
            <input
              name="coverage"
              required
              maxLength={160}
              pattern=".*\S.*"
              placeholder="General liability"
            />
          </label>
          <div className="grid sm:grid-cols-2 gap-4">
            <label>
              Start date (New York time)
              <input
                type="date"
                required
                min={today}
                value={start}
                onChange={(e) => {
                  setStart(e.target.value)
                  setEnd(anniversary(e.target.value))
                }}
              />
            </label>
            <label>
              End date (first day without coverage)
              <input type="date" required min={minEnd} value={end} onChange={(e) => setEnd(e.target.value)} />
            </label>
          </div>
          <label>
            Full-term premium (USD)
            <input
              name="premium"
              required
              inputMode="decimal"
              placeholder="0.00"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
            />
          </label>
        </fieldset>
        <div className="panel flex items-center gap-4 p-5">
          <span className="icon-box">
            <ShieldCheck size={20} />
          </span>
          <div>
            <h2 className="text-sm">Amount due at issuance</h2>
            {validTerm && (
              <p className="muted text-xs mt-1">
                {day(start)} – {day(end, -1)} · {(Date.parse(end) - Date.parse(start)) / 86_400_000} days
              </p>
            )}
          </div>
          <strong className="ml-auto text-lg break-all">{cents ? money(cents) : "—"}</strong>
        </div>
        {error && <ErrorNotice message={error} />}
        <div className="flex justify-end gap-3">
          <Button type="button" variant="outline" disabled={busy} onClick={() => (location.hash = "/")}>
            Cancel
          </Button>
          <Button disabled={busy}>
            {busy ? "Issuing…" : "Issue policy"}
            <ArrowRight />
          </Button>
        </div>
      </form>
    </div>
  )
}
