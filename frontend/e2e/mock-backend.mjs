import { createServer } from "node:http"

const frame = (event) => `data: ${JSON.stringify(event)}\n\n`
const answer = "Here is the latest verified result."
// Saved threads, like the backend's checkpoints: id -> messages.
const conversations = new Map()
// The backend's conversation index: id -> { title, updated_at }.
const index = new Map()
export const feedback = []

async function json(request) {
  let body = ""
  for await (const chunk of request) body += chunk
  return JSON.parse(body || "{}")
}

const server = createServer(async (request, response) => {
  if (request.url === "/health") {
    response.writeHead(200, { "Content-Type": "application/json" })
    response.end('{"status":"ok"}')
    return
  }

  if (!request.headers.authorization?.startsWith("Bearer ")) {
    response.writeHead(401, { "Content-Type": "application/json" })
    response.end('{"detail":"Login required."}')
    return
  }

  if (request.url === "/v1/conversations" && request.method === "GET") {
    response.writeHead(200, { "Content-Type": "application/json" })
    response.end(JSON.stringify(
      [...index].map(([conversation_id, entry]) => ({ conversation_id, ...entry }))
    ))
    return
  }
  const conversation = request.url.match(/^\/v1\/conversations\/([\w-]+)$/)?.[1]
  if (conversation && request.method === "PATCH") {
    const entry = index.get(conversation)
    if (entry) entry.title = (await json(request)).title
    response.writeHead(entry ? 204 : 404)
    response.end()
    return
  }
  if (conversation && request.method === "GET") {
    response.writeHead(200, { "Content-Type": "application/json" })
    response.end(JSON.stringify({
      conversation_id: conversation,
      messages: conversations.get(conversation) ?? [],
    }))
    return
  }
  if (conversation && request.method === "DELETE") {
    conversations.delete(conversation)
    index.delete(conversation)
    response.writeHead(204)
    response.end()
    return
  }
  if (request.url === "/v1/profile" && request.method === "PUT") {
    const { profile, study_level, goals } = await json(request)
    const ok = profile === "law_student" && study_level === "master" && goals.join() === "study,research"
    response.writeHead(ok ? 204 : 422)
    response.end()
    return
  }
  if (request.url === "/v1/feedback" && request.method === "POST") {
    feedback.push(await json(request))
    response.writeHead(204)
    response.end()
    return
  }

  if (request.url !== "/v1/chat/stream" || request.method !== "POST") {
    response.writeHead(404)
    response.end()
    return
  }

  const { message, conversation_id, regenerate } = await json(request)
  if (!index.has(conversation_id)) index.set(conversation_id, { title: message })
  index.get(conversation_id).updated_at = new Date().toISOString()
  let thread = conversations.get(conversation_id) ?? []
  // Like the backend: a regenerated question replaces the latest turn.
  if (regenerate && thread.at(-2)?.text === message) thread = thread.slice(0, -2)
  conversations.set(conversation_id, [
    ...thread,
    { id: `u-${Date.now()}`, role: "user", text: message },
    { id: `a-${Date.now()}`, role: "assistant", text: answer, state: "complete", tools: [] },
  ])

  response.writeHead(200, {
    "Content-Type": "text/event-stream",
    "Cache-Control": "no-cache, no-transform",
  })
  response.write(frame({
    type: "start",
    conversation_id,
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
      text: answer,
    }))
    response.end(frame({ type: "done" }))
  }, 800)
})

server.listen(18100, "127.0.0.1")

const shutdown = () => server.close(() => process.exit(0))
process.on("SIGINT", shutdown)
process.on("SIGTERM", shutdown)
