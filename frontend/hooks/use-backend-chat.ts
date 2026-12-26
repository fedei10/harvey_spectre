"use client"

import { useEffect, useRef, useState } from "react"
import {
  readChatStream,
  type ChatMessage,
  type TurnOptions,
} from "@/lib/chat-stream"

export function useBackendChat(conversationId: string, restore = false) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [status, setStatus] = useState<"ready" | "submitted" | "streaming">(
    "ready"
  )
  const [error, setError] = useState<Error>()
  const [loading, setLoading] = useState(restore)
  const conversation = useRef(conversationId)
  const active = useRef<AbortController | null>(null)
  const lastMode = useRef<TurnOptions["mode"]>(undefined)

  useEffect(
    () => () => {
      active.current?.abort()
    },
    []
  )

  // Opened from a link or a refresh: replay the saved thread.
  useEffect(() => {
    if (!restore) return
    const controller = new AbortController()
    fetch(`/api/conversations/${encodeURIComponent(conversationId)}`, {
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok)
          throw new Error(
            (await response.text()) || "Could not load this conversation."
          )
        const data = await response.json()
        if (Array.isArray(data?.messages)) setMessages(data.messages)
      })
      .catch((cause) => {
        if (!controller.signal.aborted)
          setError(cause instanceof Error ? cause : new Error(String(cause)))
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [conversationId, restore])

  async function sendMessage(
    text: string,
    model?: string,
    options: TurnOptions = {},
    regenerate = false
  ) {
    if (!text.trim() || active.current) return
    lastMode.current = options.mode
    const controller = new AbortController()
    active.current = controller
    const replyId = crypto.randomUUID()
    let receivedText = false
    const upsertReply = (update: (message: ChatMessage) => ChatMessage) =>
      setMessages((previous) => {
        const existing = previous.find((message) => message.id === replyId)
        if (existing)
          return previous.map((message) =>
            message.id === replyId ? update(message) : message
          )
        return [
          ...previous,
          update({
            id: replyId,
            role: "assistant",
            text: "",
            state: "writing",
            tools: [],
            createdAt: Date.now(),
          }),
        ]
      })
    const updateReply = (update: Partial<ChatMessage>) =>
      upsertReply((message) => ({ ...message, ...update }))
    setError(undefined)
    setStatus("submitted")
    setMessages((previous) => [
      ...previous,
      {
        id: crypto.randomUUID(),
        role: "user",
        text: text.trim(),
        createdAt: Date.now(),
      },
    ])
    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: text.trim(),
          conversation_id: conversation.current,
          model,
          ...options,
          // The backend replaces the latest turn instead of adding one.
          ...(regenerate && { regenerate: true }),
        }),
        signal: controller.signal,
      })
      if (!response.ok)
        throw new Error(
          (await response.text()) ||
            "The chat backend could not complete your request."
        )
      if (
        !response.body ||
        !response.headers.get("content-type")?.includes("text/event-stream")
      ) {
        throw new Error("Invalid response from the chat backend.")
      }
      for await (const event of readChatStream(response.body)) {
        if (controller.signal.aborted) break
        if (event.type === "start") conversation.current = event.conversation_id
        if (event.type === "error") throw new Error(event.message)
        if (event.type === "tool_start") {
          setStatus("streaming")
          upsertReply((message) => ({
            ...message,
            tools: [
              ...(message.tools ?? []).filter(
                (activity) => activity.id !== event.call_id
              ),
              {
                id: event.call_id,
                name: event.name,
                input: event.input,
                state: "running",
              },
            ],
          }))
        }
        if (event.type === "tool_result") {
          upsertReply((message) => ({
            ...message,
            tools: (message.tools ?? []).map((activity) =>
              activity.id === event.call_id
                ? {
                    ...activity,
                    state: event.error ? "error" : "complete",
                    output: event.output,
                    error: event.error ?? undefined,
                  }
                : activity
            ),
          }))
        }
        if (event.type === "delta") {
          setStatus("streaming")
          receivedText = true
          upsertReply((message) => ({
            ...message,
            text: message.text + event.text,
          }))
        }
        if (event.type === "replace") {
          receivedText = event.text !== ""
          upsertReply((message) => ({ ...message, text: event.text }))
        }
      }
      if (controller.signal.aborted) updateReply({ state: "stopped" })
      else if (!receivedText)
        throw new Error("The backend returned an empty response.")
      else updateReply({ state: "complete" })
    } catch (cause) {
      updateReply({ state: controller.signal.aborted ? "stopped" : "error" })
      if (!controller.signal.aborted)
        setError(
          cause instanceof Error ? cause : new Error("Chat request failed.")
        )
    } finally {
      active.current = null
      setStatus("ready")
    }
  }

  function regenerate() {
    if (active.current) return
    const index = messages.findLastIndex((m) => m.role === "user")
    if (index === -1) return
    setMessages((previous) => previous.slice(0, index))
    return sendMessage(
      messages[index].text,
      undefined,
      // The backend still holds the conversation's document.
      { mode: lastMode.current },
      true
    )
  }

  return {
    messages,
    status,
    error,
    loading,
    sendMessage,
    regenerate,
    stop: () => active.current?.abort(),
    clearError: () => setError(undefined),
  }
}
