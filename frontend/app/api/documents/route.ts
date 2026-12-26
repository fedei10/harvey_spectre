import { observeProxy } from "@/lib/proxy-telemetry"
import { auth } from "@clerk/nextjs/server"

const MAX_BYTES = 5 * 1024 * 1024

export async function POST(req: Request) {
  return observeProxy("/api/documents", (id) => forwardDocument(req, id))
}

/** Extracts the text of an attached file. Errors are the backend's short codes. */
async function forwardDocument(req: Request, requestId: string) {
  const token = await (await auth()).getToken()
  if (!token) return new Response("Login required.", { status: 401 })
  if (Number(req.headers.get("content-length")) > MAX_BYTES)
    return new Response("too_large", { status: 413 })
  const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000"
  try {
    const response = await fetch(`${backend.replace(/\/$/, "")}/v1/documents`, {
      method: "POST",
      headers: {
        "Content-Type": "application/octet-stream",
        "X-Request-ID": requestId,
        Authorization: `Bearer ${token}`,
      },
      body: await req.arrayBuffer(),
      signal: req.signal,
      cache: "no-store",
    })
    const data = await response.json().catch(() => null)
    if (!response.ok)
      return new Response(
        typeof data?.detail === "string" ? data.detail : "failed",
        { status: response.status }
      )
    return Response.json(data)
  } catch {
    return new Response("failed", { status: 502 })
  }
}
