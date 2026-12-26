export async function observeProxy(
  route: "/api/chat" | "/api/models" | "/api/documents" | "/api/admin/export",
  handler: (requestId: string) => Promise<Response>
) {
  const requestId = crypto.randomUUID()
  const started = performance.now()
  let status = 500
  try {
    const response = await handler(requestId)
    status = response.status
    response.headers.set("X-Request-ID", requestId)
    return response
  } finally {
    // For SSE this measures time to response headers, never consumes the body.
    console.info(JSON.stringify({
      source: "harvey", service: "frontend", event: "proxy", route,
      request_id: requestId, status, elapsed_ms: Math.round(performance.now() - started),
    }))
  }
}
