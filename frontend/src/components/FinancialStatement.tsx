import { useState } from "react"
import { post } from "../lib/api"
import { Button } from "./ui/button"
import { ErrorNotice } from "./Common"
import { ArrowRight, ChevronRight, ReceiptText } from "lucide-react"
import { money, postedDay, signed, title } from "../lib/format"
import type { Entry, Statement } from "../types"

type Props = {
  refresh: () => void
  statement: Statement
  inspect: (entry: Entry) => void
  showAll?: () => void
}

export function FinancialStatement({ statement, inspect, showAll, refresh }: Props) {
  const rows = showAll ? statement.entries.slice(-3).reverse() : statement.entries
  return (
    <section className="panel overflow-hidden">
      <div className="panel-head">
        <h2>{showAll ? "Recent transactions" : "Financial statement"}</h2>
        {showAll ? (
          <button className="link" onClick={showAll}>
            View statement <ArrowRight size={14} />
          </button>
        ) : (
          <span className="tag">USD</span>
        )}
      </div>
      {!showAll && statement.entries[0]?.quickbooks_sync_status && (
        <Accounting statement={statement} refresh={refresh} />
      )}
      {rows.length ? (
        <table>
          <thead>
            <tr>
              <th className="hidden sm:table-cell">Posted</th>
              <th>Transaction</th>
              <th className="hidden md:table-cell">Type</th>
              <th className="text-right">Amount</th>
              <th className="text-right">
                <span className="hidden sm:inline">Running balance</span>
                <span className="sm:hidden">Balance</span>
              </th>
              <th aria-label="Inspect" className="!pl-0 w-5" />
            </tr>
          </thead>
          <tbody>
            {rows.map((entry) => (
              <tr key={entry.id} className="row-link">
                <td className="hidden sm:table-cell muted">{postedDay(entry.created_at)}</td>
                <td>
                  <button
                    className="text-left font-medium inline-flex gap-2.5 items-center"
                    onClick={() => inspect(entry)}
                  >
                    <ReceiptText size={17} className="hidden lg:block muted" />
                    {entry.description}
                  </button>
                  {!showAll && entry.quickbooks_sync_status && (
                    <p
                      className={
                        "text-xs mt-1 sm:pl-6 " +
                        (entry.quickbooks_sync_status === "failed" ? "text-red-700" : "muted")
                      }
                    >
                      QuickBooks · {title(entry.quickbooks_sync_status)}
                      {entry.quickbooks_reference && " · " + entry.quickbooks_reference}
                    </p>
                  )}
                  <p className="sm:hidden muted text-[11px] mt-1">{postedDay(entry.created_at)}</p>
                </td>
                <td className="hidden md:table-cell">
                  <span className="tag">{title(entry.entry_type)}</span>
                </td>
                <td className="text-right font-medium">{signed(entry.amount_cents)}</td>
                <td className="text-right">{money(entry.running_balance_cents)}</td>
                <td className="!pl-0">
                  <ChevronRight className="muted" size={16} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="p-6 muted border-t">No transactions posted yet.</p>
      )}
      {!showAll && (
        <div className="border-t flex flex-wrap items-center justify-between p-5 gap-3">
          <p className="muted text-xs">Select a transaction to inspect its record.</p>
          <p className="font-medium">
            Closing balance <strong className="ml-3">{money(statement.balance_cents)}</strong>
          </p>
        </div>
      )}
    </section>
  )
}

function Accounting({ statement, refresh }: { statement: Statement; refresh: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const next = statement.entries.find((e) => e.quickbooks_sync_status !== "synced")
  async function retry() {
    if (!next || busy) return
    setBusy(true)
    setError("")
    try {
      await post("/ledger/" + next.id + "/sync", {})
    } catch (e) {
      setError((e as Error).message)
    } finally {
      refresh()
      setBusy(false)
    }
  }
  return (
    <div className="bg-slate-50 px-5 py-3 border-t space-y-2">
      <div className="flex flex-wrap items-center gap-3 text-[13px]">
        <strong>QuickBooks</strong>
        {statement.quickbooks_customer_id && (
          <span className="muted">Customer {statement.quickbooks_customer_id}</span>
        )}
        <span className={next ? "text-amber-800" : "text-emerald-700"}>
          {next
            ? (next.quickbooks_sync_status === "failed" ? "Sync failed" : "Pending") +
              " · Entry #" +
              next.posted_sequence
            : "All entries synced"}
        </span>
        {next && (
          <Button size="sm" className="ml-auto" variant="outline" disabled={busy} onClick={retry}>
            {busy ? "Syncing…" : next.quickbooks_sync_status === "failed" ? "Retry sync" : "Sync now"}
          </Button>
        )}
      </div>
      {error && <ErrorNotice message={error} />}
    </div>
  )
}
