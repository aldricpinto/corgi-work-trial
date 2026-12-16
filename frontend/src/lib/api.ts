import { useCallback, useEffect, useState } from "react"

export class SessionExpired extends Error {}

export async function api<T>(url: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(url, options)
  if (response.status === 204) return undefined as T
  if (response.status === 401) {
    window.dispatchEvent(new Event("session-expired"))
    throw new SessionExpired("Choose a demo role to continue.")
  }
  const data = await response.json().catch(() => null)
  if (!response.ok || !data) {
    if (Array.isArray(data?.detail)) throw new Error(data.detail[0].msg)
    throw new Error(data?.detail || "Unable to reach the policy service. Please try again.")
  }
  return data
}

export function post<T>(url: string, body: unknown, key?: string) {
  return api<T>(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(key && { "Idempotency-Key": key }) },
    body: JSON.stringify(body),
  })
}

// Screens are keyed by route, so each mount loads one consistent resource.
export function useLoad<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState("")
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let active = true
    load()
      .then((value) => {
        if (active) setData(value)
      })
      .catch((err) => {
        if (active) setError(err.message)
      })
    return () => {
      active = false
    }
  }, [attempt])
  const refresh = useCallback(() => setAttempt((n) => n + 1), [])
  return {
    data,
    refresh,
    error,
    retry: () => {
      setError("")
      refresh()
    },
  }
}
