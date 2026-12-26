import "server-only"
import { cache } from "react"
import { auth } from "@clerk/nextjs/server"
import { redirect } from "next/navigation"
import { choose, route } from "./language"
import { sessionUser } from "./session"

const user = cache(sessionUser)

/** Every admin page calls this: a layout alone does not guard its pages. */
export async function requireAdmin(lang: string) {
  const current = await user()
  if (!current)
    redirect(
      `${route(lang, "sign-in")}?redirect_url=${encodeURIComponent(route(lang, "admin"))}`
    )
  if (current.role !== "admin") redirect(route(lang, "chat"))
}

/** GET /v1/admin/…; null when the backend or the store behind it is down. */
export async function adminData<T>(path: string): Promise<T | null> {
  const token = await (await auth()).getToken()
  const backend = (process.env.BACKEND_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "")
  try {
    const response = await fetch(`${backend}/v1/admin/${path}`, {
      headers: { Authorization: `Bearer ${token}`, "X-Request-ID": crypto.randomUUID() },
      cache: "no-store",
      signal: AbortSignal.timeout(20_000),
    })
    return response.ok ? ((await response.json()) as T) : null
  } catch {
    return null
  }
}

export function formats(lang: string) {
  const locale = lang === "ar" ? "ar-TN" : "fr-FR"
  const at = (options: Intl.DateTimeFormatOptions, tag = locale) => {
    const format = new Intl.DateTimeFormat(tag, { timeZone: "Africa/Tunis", ...options })
    return (value: string | number) => format.format(new Date(value))
  }
  const number = new Intl.NumberFormat(locale)
  const percent = new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 0 })
  return {
    t: (fr: string, ar: string) => choose(lang, fr, ar),
    number: (value: number) => number.format(value),
    share: (part: number, whole: number) => (whole ? percent.format(part / whole) : "—"),
    when: at({ day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }),
    clock: at({ day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" }, "fr-FR"),
    day: at({ day: "numeric", month: "short", timeZone: "UTC" }),
    tick: at({ day: "numeric", month: "numeric", timeZone: "UTC" }, "fr-FR"),
    /** Loki stamps are nanoseconds in a string. */
    stamp: (ns: string) => Number(ns.slice(0, -6)),
  }
}

export type Search = { searchParams: Promise<Record<string, string | string[] | undefined>> }

export type LogEvent = {
  ts: string
  service: string
  event: string
  request_id: string
  elapsed_ms: number
  duration_ms?: number
  route?: string
  status?: number
  outcome?: string
  tool?: string
  failed?: boolean
  error_type?: string
  attempt?: number
  hits?: number
  count?: number
}
