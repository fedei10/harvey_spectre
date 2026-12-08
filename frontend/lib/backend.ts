import { auth } from "@clerk/nextjs/server"

/** Call FastAPI with the caller's Clerk token and relay status and body. */
export async function backend(path: string, init: RequestInit = {}) {
  const token = await (await auth()).getToken()
  if (!token) return new Response("Login required.", { status: 401 })
  const base = (process.env.BACKEND_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "")
  try {
    const response = await fetch(base + path, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...init.headers,
        Authorization: `Bearer ${token}`,
      },
      cache: "no-store",
    })
    if (!response.ok) {
      const data = await response.json().catch(() => null)
      return new Response(
        typeof data?.detail === "string" ? data.detail : "Backend request failed.",
        { status: response.status }
      )
    }
    if (response.status === 204) return new Response(null, { status: 204 })
    return new Response(response.body, {
      status: response.status,
      headers: {
        "Content-Type": response.headers.get("content-type") ?? "application/json",
        "Cache-Control": "private, no-store",
      },
    })
  } catch {
    return new Response("Could not reach the backend.", { status: 502 })
  }
}

/** IDs the browser generates (UUIDs); anything else never reaches FastAPI. */
export const isConversationId = (id: string) => /^[\w-]{1,200}$/.test(id)
