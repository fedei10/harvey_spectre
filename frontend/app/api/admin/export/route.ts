import { auth } from "@clerk/nextjs/server"
import { csv, periodOf } from "@/lib/admin-format"
import { observeProxy } from "@/lib/proxy-telemetry"

const COLUMNS = {
  feedback: ["created_at", "rating", "question", "comment", "answer"],
  gaps: ["last_seen", "signal", "law", "count", "question"],
}

/** The backend checks the admin role. */
export async function GET(request: Request) {
  return observeProxy("/api/admin/export", async (requestId) => {
    const query = new URL(request.url).searchParams
    const kind = query.get("kind")
    if (kind !== "feedback" && kind !== "gaps") return new Response("Unknown export.", { status: 400 })
    const token = await (await auth()).getToken()
    if (!token) return new Response("Login required.", { status: 401 })
    const backend = (process.env.BACKEND_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "")
    const days = kind === "gaps" ? `&days=${periodOf(query.get("days"))}` : ""
    try {
      const response = await fetch(`${backend}/v1/admin/${kind}?limit=1000${days}`, {
        headers: { Authorization: `Bearer ${token}`, "X-Request-ID": requestId },
        cache: "no-store",
      })
      if (!response.ok) return new Response("Export unavailable.", { status: response.status })
      const { items } = await response.json()
      return new Response(csv(items, COLUMNS[kind]), {
        headers: {
          "Content-Type": "text/csv; charset=utf-8",
          "Content-Disposition": `attachment; filename="9anounji-${kind}.csv"`,
          "Cache-Control": "no-store",
        },
      })
    } catch {
      return new Response("Could not reach the backend.", { status: 502 })
    }
  })
}
