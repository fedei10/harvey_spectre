import { observeProxy } from "@/lib/proxy-telemetry"
import { auth } from "@clerk/nextjs/server"
export async function GET() {
  return observeProxy("/api/models", forwardModels)
}

async function forwardModels(requestId: string) {
  const token = await (await auth()).getToken()
  if (!token) return new Response("Login required.", { status: 401 })
  const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000"
  try {
    const response = await fetch(`${backend.replace(/\/$/, "")}/v1/models`, {
      method: "GET",
      headers: { "Content-Type": "application/json", "X-Request-ID": requestId, Authorization: `Bearer ${token}` },
      cache: "no-store",
    })
    if (!response.ok) {
      const data = await response.json().catch(() => null)
      return new Response(
        typeof data?.detail === "string"
          ? data.detail
          : "Failed to fetch models.",
        { status: response.status }
      )
    }
    const models = await response.json()
    return new Response(JSON.stringify(models), {
      headers: { "Content-Type": "application/json" },
    })
  } catch {
    return new Response("Could not reach the backend.", { status: 502 })
  }
}
