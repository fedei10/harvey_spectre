import { createServer } from "node:http"

const frame = (event) => `data: ${JSON.stringify(event)}\n\n`

const server = createServer((request, response) => {
  if (request.url === "/health") {
    response.writeHead(200, { "Content-Type": "application/json" })
    response.end('{"status":"ok"}')
    return
  }

  if (request.url !== "/v1/chat/stream" || request.method !== "POST") {
    response.writeHead(404)
    response.end()
    return
  }

  if (!request.headers.authorization?.startsWith("Bearer ")) {
    response.writeHead(401, { "Content-Type": "application/json" })
    response.end('{"detail":"Login required."}')
    return
  }

  response.writeHead(200, {
    "Content-Type": "text/event-stream",
    "Cache-Control": "no-cache, no-transform",
  })
  response.write(frame({
    type: "start",
    conversation_id: "e2e-thread",
    message_id: "e2e-message",
  }))
  response.write(frame({
    type: "tool_start",
    call_id: "web-call-1",
    name: "web_search",
    input: { query: "current Tunisia news", max_results: 5 },
  }))

  setTimeout(() => {
    response.write(frame({
      type: "tool_result",
      call_id: "web-call-1",
      name: "web_search",
      output: {
        status: "ok",
        provider: "tavily",
        results: [{
          title: "Tunisia update",
          url: "https://example.com/tunisia",
        }],
      },
      error: null,
    }))
    response.write(frame({
      type: "delta",
      text: "Here is the latest verified result.",
    }))
    response.end(frame({ type: "done" }))
  }, 800)
})

server.listen(18100, "127.0.0.1")

const shutdown = () => server.close(() => process.exit(0))
process.on("SIGINT", shutdown)
process.on("SIGTERM", shutdown)
