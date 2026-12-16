import { useState } from "react"
import { Banknote, ChevronRight, CircleDollarSign, Plus, Search, ShieldCheck } from "lucide-react"
import { api, useLoad } from "../lib/api"
import { day, money } from "../lib/format"
import { LoadState, Metrics, Status } from "../components/Common"
import { Button } from "../components/ui/button"
import type { Policy, Role } from "../types"
import PolicyDetails from "./PolicyDetails"

export default function Policies({ role }: { role: Role }) {
  const result = useLoad(() => api<Policy[]>("/policies"))
  const [query, setQuery] = useState("")
  const policies = result.data
  if (!policies) return <LoadState {...result} />
  const broker = role === "broker"
  if (!broker && policies.length === 1) return <PolicyDetails id={policies[0].id} role={role} single />
  const visible = policies.filter((p) =>
    (p.policy_number + " " + p.customer.business_name)
      .toLowerCase()
      .includes(query.trim().toLowerCase()),
  )
  const balances = policies.map((p) => p.balance_cents)
  return (
    <>
      <div className="flex items-center justify-between gap-3">
        <h1>{broker ? "Policies" : "My policies"}</h1>
        {broker && (
          <Button asChild className="shadow-xs">
            <a href="#/new">
              <Plus />
              New policy
            </a>
          </Button>
        )}
      </div>
      <Metrics
        items={[
          {
            label: "Active policies",
            value: policies.filter((p) => p.status === "active").length,
            icon: ShieldCheck,
          },
          {
            label: "Outstanding balance",
            value: money(balances.reduce((n, b) => n + Math.max(b, 0), 0)),
            icon: CircleDollarSign,
            highlight: true,
          },
          {
            label: "Refunds due",
            value: money(balances.reduce((n, b) => n - Math.min(b, 0), 0)),
            icon: Banknote,
          },
        ]}
      />
      <section className="panel overflow-hidden">
        <div className="panel-head flex-wrap">
          <h2>
            All policies <span className="tag ml-1">{policies.length}</span>
          </h2>
          <div className="relative w-full sm:w-72">
            <Search className="absolute top-3 left-3 muted" size={16} />
            <input
              type="search"
              placeholder="Search customer or policy"
              aria-label="Search policies"
              style={{ paddingLeft: 36 }}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
        </div>
        {visible.length ? (
          <table>
            <thead>
              <tr>
                <th>Customer</th>
                <th className="hidden lg:table-cell">Policy number</th>
                <th className="hidden md:table-cell">Coverage dates</th>
                <th>Status</th>
                <th className="text-right sm:!pr-[52px]">Balance</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((p) => (
                <tr key={p.id} className="row-link">
                  <td className="max-w-[14rem]">
                    <a href={`#/policies/${p.id}`} className="font-medium [overflow-wrap:anywhere]">
                      {p.customer.business_name}
                    </a>
                    {p.policy_number === "DEBRIEF-001" && (
                      <span className="tag ml-2 bg-indigo-50 text-indigo-800">Live debrief</span>
                    )}
                    <div className="lg:hidden muted text-[11px] mt-1 break-all">{p.policy_number}</div>
                  </td>
                  <td className="hidden lg:table-cell muted">{p.policy_number}</td>
                  <td className="hidden md:table-cell muted text-[13px]">
                    {p.cancelled_effective_date
                      ? "Cancellation · " + day(p.cancelled_effective_date)
                      : day(p.start_date) + " – " + day(p.end_date, -1)}
                  </td>
                  <td>
                    <Status status={p.status} />
                  </td>
                  <td>
                    <span className="flex items-center justify-end gap-3 font-medium">
                      {money(p.balance_cents)}
                      <ChevronRight className="hidden sm:block muted" size={16} />
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted text-center p-10 border-t">
            {policies.length ? "No policies match this search." : "No policies issued yet."}
          </p>
        )}
      </section>
    </>
  )
}
