import { ArrowRight } from "lucide-react"
import type { Role } from "../types"

const portals = [
  {
    role: "broker",
    name: "Broker",
    description: "Issue policies, review coverage and track customer balances.",
  },
  {
    role: "policyholder",
    name: "Policyholder",
    description: "View your coverage, balance and detailed financial statement.",
  },
] as const

export default function DemoAccess({ choose, busy }: { choose: (role: Role) => void; busy: boolean }) {
  return (
    <div className="mx-auto max-w-[760px] sm:pt-[clamp(16px,8vh,110px)]">
      <div className="text-center mb-9">
        <h1 className="sm:text-[36px]">Choose your portal</h1>
        <p className="muted mt-3 text-[15px]">
          Select a role to explore the demo with fictional business data.
        </p>
      </div>
      <div className="grid sm:grid-cols-2 gap-5">
        {portals.map(({ role, name, description }) => (
          <button
            key={role}
            disabled={busy}
            onClick={() => choose(role)}
            className="panel text-left overflow-hidden group hover:border-indigo-400 hover:shadow-md disabled:opacity-60"
          >
            <div
              className={`grid place-items-center h-28 sm:h-44 ${role === "broker" ? "bg-[#f0efff]" : "bg-[#e5f5f2]"}`}
            >
              <img className="h-24 sm:h-36" src={`/${role}.svg`} alt="" />
            </div>
            <div className="p-5 sm:p-7">
              <h2 className="text-[22px]">{name}</h2>
              <p className="mt-2 muted leading-relaxed">{description}</p>
              <span className="mt-5 sm:mt-8 flex items-center justify-between text-primary font-semibold">
                Open {role} portal <ArrowRight size={18} />
              </span>
            </div>
          </button>
        ))}
      </div>
    </div>
  )
}
