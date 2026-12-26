export type ChatMessage = {
  id: string
  role: "user" | "assistant"
  text: string
  state?: "writing" | "complete" | "stopped" | "error"
  tools?: ToolActivity[]
  // Only live messages have one; restored history carries no timestamps.
  createdAt?: number
}

/** Options of one turn, beyond its text and model. */
export type TurnOptions = {
  mode?: "research"
  document?: string
}

export type ToolActivity = {
  id: string
  name: string
  input: unknown
  state: "running" | "complete" | "error"
  output?: unknown
  error?: string
}

export type ChatEvent =
  | { type: "start"; conversation_id: string; message_id: string }
  | { type: "delta"; text: string }
  // The whole reply so far: a failed or unusable attempt was rewritten.
  | { type: "replace"; text: string }
  | {
      type: "tool_start"
      call_id: string
      name: string
      input: unknown
    }
  | {
      type: "tool_result"
      call_id: string
      name: string
      output: unknown
      error: string | null
    }
  | { type: "error"; message: string }
  | { type: "done" }

function parseEvent(data: string): ChatEvent {
  const event = JSON.parse(data)
  if (
    (event?.type === "start" &&
      typeof event.conversation_id === "string" &&
      typeof event.message_id === "string") ||
    ((event?.type === "delta" || event?.type === "replace") &&
      typeof event.text === "string") ||
    (event?.type === "tool_start" &&
      typeof event.call_id === "string" &&
      typeof event.name === "string" &&
      "input" in event) ||
    (event?.type === "tool_result" &&
      typeof event.call_id === "string" &&
      typeof event.name === "string" &&
      "output" in event &&
      (event.error === null || typeof event.error === "string")) ||
    (event?.type === "error" && typeof event.message === "string") ||
    event?.type === "done"
  )
    return event
  throw new Error("Invalid response from the chat backend.")
}

// Decode bytes incrementally: a network chunk can split an SSE frame or UTF-8 character.
export async function* readChatStream(
  body: ReadableStream<Uint8Array>
): AsyncGenerator<ChatEvent> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ""
  let data: string[] = []
  try {
    while (true) {
      const { value, done } = await reader.read()
      buffer += decoder.decode(value, { stream: !done })
      let newline: number
      while ((newline = buffer.indexOf("\n")) !== -1) {
        const line = buffer.slice(0, newline).replace(/\r$/, "")
        buffer = buffer.slice(newline + 1)
        if (line === "" && data.length) {
          const event = parseEvent(data.join("\n"))
          data = []
          yield event
          if (event.type === "done") return
        } else if (line.startsWith("data:")) {
          data.push(line.slice(5).replace(/^ /, ""))
        }
      }
      if (done)
        throw new Error(
          "The connection ended before the response finished. You can send a follow-up message."
        )
    }
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}
