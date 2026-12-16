import { PayNow, PaymentHistory, RefundHistory } from "../components/Payments"
import { Button } from "../components/ui/button"
import { ChangeCoverage } from "../components/ChangeCoverage"
import { useEffect, useState } from "react"
import {
  Plus,
  CalendarDays,
  CheckCircle2,
  CircleDollarSign,
  CreditCard,
  FileText,
  ShieldCheck,
  X,
} from "lucide-react"
import { Back, LoadState, Metrics, Status } from "../components/Common"
import { CalculationSheet } from "../components/CalculationSheet"
import { FinancialStatement } from "../components/FinancialStatement"
import { PolicyHistory } from "../components/PolicyHistory"
import { api, useLoad } from "../lib/api"
import { day, money } from "../lib/format"
import type { Coverage, Detail, Entry, Payment, Refund, PolicyEvent, Role, Statement } from "../types"

const tabs = ["Overview", "Financial statement", "Policy history"] as const

function Coverages({
  policy,
  edit,
}: {
  policy: Detail
  edit?: (target: Coverage | "new" | "cancel") => void
}) {
  return (
    <section className="panel overflow-hidden">
      <div className="panel-head">
        <h2>Coverages</h2>
        {edit && policy.coverages.length === 1 && (
          <Button size="sm" onClick={() => edit("new")}>
            <Plus />
            Add coverage
          </Button>
        )}
      </div>
      {policy.coverages.length ? (
        <table>
          <thead>
            <tr>
              <th>Coverage</th>
              <th>Effective date</th>
              <th className="text-right">Full-term premium</th>
            </tr>
          </thead>
          <tbody>
            {policy.coverages.map((c) => (
              <tr key={c.id}>
                <td>
                  <div className="flex items-center gap-3 font-medium [overflow-wrap:anywhere]">
                    <span className="icon-box hidden sm:inline-flex">
                      <ShieldCheck size={19} />
                    </span>
                    <div>
                      {c.name}
                      {edit && (
                        <button className="link block mt-1 text-xs" onClick={() => edit(c)}>
                          Correct date
                        </button>
                      )}
                    </div>
                  </div>
                </td>
                <td>
                  {day(c.effective_date)}
                  {policy.cancelled_effective_date &&
                    policy.cancelled_effective_date <= c.effective_date &&
                    " · No covered days"}
                </td>
                <td className="text-right font-medium">{money(c.full_term_premium_cents)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="p-5 muted">No coverage recorded.</p>
      )}
    </section>
  )
}

export default function PolicyDetails({
  id,
  role,
  single,
}: {
  id: string
  role: Role
  single?: boolean
}) {
  const [tab, setTab] = useState<(typeof tabs)[number]>("Overview")
  const [editing, edit] = useState<Coverage | "new" | "cancel">()
  const [saved, setSaved] = useState("")
  const [selected, inspect] = useState<Entry>()
  const [issued, setIssued] = useState(() => sessionStorage.getItem("issued") === id)
  const url = "/policies/" + id
  const result = useLoad(async () => {
    // Once a payment is confirmed, read the totals after its ledger commit.
    const [payments, refunds] = await Promise.all([
      api<Payment[]>(url + "/payments"),
      api<Refund[]>(url + "/refunds"),
    ])
    const [policy, statement, events] = await Promise.all([
      api<Detail>(url),
      api<Statement>(url + "/statement"),
      api<PolicyEvent[]>(url + "/history"),
    ])
    return { policy, statement, events, payments, refunds }
  })
  useEffect(() => {
    window.addEventListener("focus", result.refresh)
    return () => window.removeEventListener("focus", result.refresh)
  }, [result.refresh])
  if (!result.data || result.error) return <LoadState {...result} />
  const { policy, statement, events, payments, refunds } = result.data
  const balance = policy.balance_cents
  const operationId =
    selected?.entry_type === "refund_reversal"
      ? statement.entries.find((e) => e.id === selected.original_entry_id)?.payment_operation_id
      : selected?.payment_operation_id
  function confirmed() {
    setSaved(
      editing === "cancel"
        ? "Cancellation recorded. Review the statement for credits and refunds."
        : editing === "new"
          ? "Coverage added and premium posted."
          : "Effective date corrected and adjustment posted.",
    )
    setIssued(false)
    sessionStorage.removeItem("issued")
    edit(undefined)
    result.refresh()
  }
  return (
    <>
      {!single && <Back />}
      {(issued || saved) && role === "broker" && (
        <div
          role="status"
          className="flex gap-2 items-center rounded-lg bg-emerald-50 text-emerald-800 p-3 mb-5"
        >
          <CheckCircle2 size={17} />
          {saved || "Policy issued and premium posted."}
          <button
            className="ml-auto"
            aria-label="Dismiss"
            onClick={() => {
              sessionStorage.removeItem("issued")
              setSaved("")
              setIssued(false)
            }}
          >
            <X size={16} />
          </button>
        </div>
      )}
      <div className="flex gap-3 items-center flex-wrap">
        <h1 className="[overflow-wrap:anywhere] min-w-0">{policy.customer.business_name}</h1>
        <Status status={policy.status} />
        {role === "broker" && !policy.cancelled_effective_date && (
          <Button className="ml-auto" variant="outline" size="sm" onClick={() => edit("cancel")}>
            Cancel policy
          </Button>
        )}
      </div>
      <div className="flex items-center flex-wrap gap-x-4 gap-y-2 mt-3 text-[13px] muted">
        <span className="font-medium">{policy.policy_number}</span>
        <span className="inline-flex items-center gap-2 sm:border-l sm:pl-4">
          <CalendarDays size={15} />
          Original term · {day(policy.start_date)} – {day(policy.end_date, -1)}
        </span>
        {policy.cancelled_effective_date && (
          <strong>Cancellation effective {day(policy.cancelled_effective_date)}</strong>
        )}
      </div>
      <Metrics
        items={[
          { label: "Net premium", value: money(policy.net_premium_cents), icon: FileText },
          { label: "Net paid", value: money(policy.net_paid_cents), icon: CreditCard },
          {
            label: balance < 0 ? "Credit balance" : "Balance due",
            value: money(Math.abs(balance)),
            icon: CircleDollarSign,
            highlight: balance !== 0,
          },
        ]}
      />
      {role === "policyholder" && (
        <PayNow url={url} balance={balance} payments={payments} refresh={result.refresh} />
      )}
      <nav aria-label="Policy sections" className="flex gap-4 sm:gap-7 border-b mb-5 text-xs sm:text-sm">
        {tabs.map((name) => (
          <button
            key={name}
            aria-current={tab === name ? "page" : undefined}
            onClick={() => setTab(name)}
            className={`pb-3 pt-1 font-medium -mb-px border-b-2 ${tab === name ? "text-primary border-primary" : "muted hover:text-foreground border-transparent"}`}
          >
            {name}
          </button>
        ))}
      </nav>
      <div className="space-y-5">
        {refunds.length > 0 &&
          (tab === "Financial statement" || (balance < 0 && tab === "Overview")) && (
            <RefundHistory
              refunds={refunds}
              broker={role === "broker" && balance < 0}
              refresh={result.refresh}
            />
          )}
        {tab === "Overview" && (
          <Coverages
            policy={policy}
            edit={role === "broker" && !policy.cancelled_effective_date ? edit : undefined}
          />
        )}
        {tab === "Policy history" ? (
          <PolicyHistory events={events} entries={statement.entries} inspect={inspect} />
        ) : (
          <FinancialStatement
            refresh={result.refresh}
            statement={statement}
            inspect={inspect}
            showAll={tab === "Overview" ? () => setTab("Financial statement") : undefined}
          />
        )}
        {tab === "Financial statement" && <PaymentHistory payments={payments} />}
      </div>
      {editing && role === "broker" && (
        <ChangeCoverage
          policy={policy}
          cancel={editing === "cancel"}
          coverage={typeof editing === "string" ? undefined : editing}
          close={() => edit(undefined)}
          saved={confirmed}
        />
      )}
      {selected && (
        <CalculationSheet
          entry={selected}
          payment={[...payments, ...refunds].find((p) => p.id === operationId)}
          policy={policy}
          event={events.find((event) => event.id === selected.policy_event_id)}
          onClose={() => inspect(undefined)}
        />
      )}
    </>
  )
}
