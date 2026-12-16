import { AlertCircle, ArrowLeft, type LucideIcon } from "lucide-react"
import { Button } from "./ui/button"
import { title } from "../lib/format"

export function LoadState({ error, retry }: { error: string; retry: () => void }) {
  return (
    <div className="text-center py-20 muted" role="status">
      {error ? (
        <>
          <ErrorNotice message={error} />
          <Button variant="outline" onClick={retry} className="mt-4">
            Try again
          </Button>
        </>
      ) : (
        "Loading…"
      )}
    </div>
  )
}

export function ErrorNotice({ message }: { message: string }) {
  return (
    <div role="alert" className="flex items-center gap-2 bg-red-50 text-red-800 p-3 rounded-lg">
      <AlertCircle size={17} />
      {message}
    </div>
  )
}

export function Back() {
  return (
    <a className="inline-flex items-center muted gap-2 hover:text-primary text-[13px] mb-5" href="#/">
      <ArrowLeft size={15} /> Policies
    </a>
  )
}

export function Status({ status }: { status: string }) {
  return (
    <span
      className={`tag ${status === "active" ? "bg-emerald-50 text-emerald-700" : status === "upcoming" ? "bg-blue-50 text-blue-700" : ""}`}
    >
      <span className="size-1.5 rounded-full bg-current" />
      {title(status)}
    </span>
  )
}

type Metric = { label: string; value: string | number; icon: LucideIcon; highlight?: boolean }
export function Metrics({ items }: { items: Metric[] }) {
  return (
    <dl className="panel grid sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x my-7 sm:py-5">
      {items.map(({ label, value, icon: Icon, highlight }) => (
        <div
          key={label}
          className="px-4 sm:px-6 lg:px-8 py-4 sm:py-1 flex sm:block justify-between items-center gap-2"
        >
          <dt className="flex items-center gap-2 muted text-[13px] font-medium">
            <Icon size={16} />
            {label}
          </dt>
          <dd
            className={`sm:mt-2 text-lg sm:text-[25px] font-semibold tracking-[-.035em] break-all ${highlight ? "text-primary" : ""}`}
          >
            {value}
          </dd>
        </div>
      ))}
    </dl>
  )
}
