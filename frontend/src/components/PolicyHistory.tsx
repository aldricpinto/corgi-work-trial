import { ShieldCheck } from "lucide-react"
import type { Entry, PolicyEvent } from "../types"
import { day, posted, signed, title } from "../lib/format"

type Props = { events: PolicyEvent[]; entries: Entry[]; inspect: (entry: Entry) => void }
export function PolicyHistory({ events, entries, inspect }: Props) {
  return (
    <section className="panel">
      <h2 className="panel-head">Policy history</h2>
      {!events.length && <p className="p-6 muted border-t">No policy changes yet.</p>}
      {events.map((event) => (
        <div key={event.id} className="flex gap-4 p-5 sm:px-6 border-t">
          <span className="icon-box">
            <ShieldCheck size={18} />
          </span>
          <div className="space-y-1.5 min-w-0 [overflow-wrap:anywhere]">
            <h3>
              {event.event_type === "issued"
                ? "Policy issued"
                : event.event_type === "endorsed"
                  ? "Coverage added"
                  : event.event_type === "corrected"
                    ? "Effective date corrected"
                    : title(event.event_type)}
            </h3>
            <p>
              {event.event_type === "cancelled"
                ? "First uncovered day · "
                : event.details.coverage_name + " · "}
              {event.details.previous_effective_date
                ? day(event.details.previous_effective_date) + " → "
                : event.event_type === "cancelled"
                  ? ""
                  : "Effective "}
              {day(event.effective_date)}
              {event.details.adjustment_cents !== undefined && (
                <strong> · {signed(event.details.adjustment_cents)}</strong>
              )}
            </p>
            {event.reason && <p>{event.reason}</p>}
            <p className="muted text-xs">
              Recorded {posted(event.created_at)} by {event.actor}
            </p>
            {entries
              .filter((e) => e.policy_event_id === event.id)
              .map((e) => (
                <button key={e.id} className="link mr-4" onClick={() => inspect(e)}>
                  View transaction #{e.posted_sequence}
                </button>
              ))}
          </div>
        </div>
      ))}
    </section>
  )
}
