import { useEffect, useState } from "react"
import { ArrowLeftRight, FlaskConical } from "lucide-react"
import { api, post, SessionExpired } from "./lib/api"
import { title } from "./lib/format"
import type { Role } from "./types"
import { ErrorNotice } from "./components/Common"
import { Button } from "./components/ui/button"
import DemoAccess from "./pages/DemoAccess"
import Policies from "./pages/Policies"
import CreatePolicy from "./pages/CreatePolicy"
import PolicyDetails from "./pages/PolicyDetails"

export default function App() {
  const [role, setRole] = useState<Role | null>()
  const [route, setRoute] = useState(location.hash)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    const navigate = () => {
      setRoute(location.hash)
      window.scrollTo(0, 0)
    }
    const expire = () => {
      setRole(null)
      location.hash = "/"
    }
    window.addEventListener("hashchange", navigate)
    window.addEventListener("session-expired", expire)
    api<{ role: Role }>("/session")
      .then((data) => setRole(data.role))
      .catch((err) => {
        if (!(err instanceof SessionExpired)) setError(err.message)
        setRole(null)
      })
    return () => {
      window.removeEventListener("hashchange", navigate)
      window.removeEventListener("session-expired", expire)
    }
  }, [])

  async function choose(next: Role | null) {
    setBusy(true)
    setError("")
    try {
      if (next) await post("/session", { role: next })
      else {
        await api("/session", { method: "DELETE" })
        sessionStorage.removeItem("issued")
      }
      location.hash = "/"
      setRoute("#/")
      setRole(next)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const policyId = route.match(/^#\/policies\/([\da-f-]+)$/i)?.[1]
  return (
    <>
      <header className="border-b bg-white">
        <div className="wrap flex items-center justify-between h-[68px]">
          <a href="#/" className="flex items-center gap-2 text-[24px] font-bold tracking-[-.06em]">
            <img src="/mark.svg" alt="" width={30} />
            Corgi
            {role && (
              <span className="hidden sm:block border-l ml-3 pl-5 text-sm font-medium tracking-normal muted">
                {title(role)} portal
              </span>
            )}
          </a>
          <div className="flex gap-3 items-center">
            <span className="tag bg-indigo-50 text-indigo-700">
              <FlaskConical size={13} />
              Demo
            </span>
            {role && (
              <Button variant="ghost" size="sm" disabled={busy} onClick={() => choose(null)}>
                <ArrowLeftRight />
                Switch role
              </Button>
            )}
          </div>
        </div>
      </header>
      <main className="wrap pt-7 sm:pt-10 pb-16">
        {error && <ErrorNotice message={error} />}
        {role === undefined ? (
          <p role="status">Loading…</p>
        ) : !role ? (
          <DemoAccess choose={choose} busy={busy} />
        ) : route === "#/new" && role === "broker" ? (
          <CreatePolicy />
        ) : policyId ? (
          <PolicyDetails key={policyId} id={policyId} role={role} />
        ) : (
          <Policies role={role} />
        )}
      </main>
    </>
  )
}
