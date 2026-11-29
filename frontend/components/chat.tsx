"use client"

import {
  AssistantRuntimeProvider,
  ThreadPrimitive,
  useExternalStoreRuntime,
  type ThreadMessageLike,
} from "@assistant-ui/react"
import type { UIMessage } from "ai"
import { XIcon } from "lucide-react"

import {
  Conversation,
  ConversationContent,
  ConversationDownload,
  ConversationEmptyState,
  ConversationScrollButton,
} from "@/components/ai-elements/conversation"
import { Shimmer } from "@/components/ai-elements/shimmer"
import { ChatMessage } from "@/components/chat-message"
import { PromptForm } from "@/components/prompt-form"
import { Suggestions } from "@/components/suggestions"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { useBackendChat } from "@/hooks/use-backend-chat"
import type { ChatMessage as BackendMessage } from "@/lib/chat-stream"

const toUIMessage = (message: BackendMessage): UIMessage => ({
  id: message.id,
  role: message.role,
  parts: [{ type: "text", text: message.text }],
  metadata: message.state,
})

function formatForDownload(message: UIMessage) {
  const text = message.parts
    .map((part) => (part.type === "text" ? part.text : ""))
    .join("")
  const incomplete =
    message.metadata === "stopped" || message.metadata === "error"
  return `## ${message.role === "user" ? "You" : "Harvey"}\n\n${text}${incomplete ? "\n\n_Response incomplete._" : ""}`
}

function toThreadMessage(message: BackendMessage): ThreadMessageLike {
  return {
    id: message.id,
    role: message.role,
    content: message.text,
    metadata: { custom: { state: message.state } },
  }
}

export function Chat({ onSend }: { onSend: (message: string) => void }) {
  const { messages, sendMessage, status, stop, error, clearError } =
    useBackendChat()

  const isBusy = status !== "ready"
  const messagesById = new Map(messages.map((message) => [message.id, message]))
  const send = (text: string, model?: string) => {
    if (isBusy || !text.trim()) return
    onSend(text)
    return sendMessage(text, model)
  }
  const runtime = useExternalStoreRuntime({
    messages,
    convertMessage: toThreadMessage,
    isRunning: isBusy,
    onCancel: async () => stop(),
    onNew: async ({ content }) => {
      await send(
        content
          .flatMap((part) => (part.type === "text" ? [part.text] : []))
          .join("")
      )
    },
  })

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ThreadPrimitive.Root className="mx-auto flex min-h-0 w-full flex-1 flex-col">
        <Conversation className="chat-thread min-h-0">
          <ConversationContent className="chat-column py-6 sm:py-8">
            <ThreadPrimitive.Empty>
              <ConversationEmptyState className="chat-welcome min-h-[clamp(18rem,49svh,32rem)] gap-5">
                <span
                  aria-hidden="true"
                  className="grid size-12 place-items-center rounded-2xl bg-primary font-serif text-2xl text-primary-foreground"
                >
                  h.
                </span>
                <h2 className="chat-welcome-title">
                  Big thoughts.
                  <br />
                  <span className="text-primary">Clear next steps.</span>
                </h2>
                <p className="chat-welcome-description text-muted-foreground">
                  Ask a question, work through an idea, or start a draft.
                </p>
                <Suggestions disabled={isBusy} onSelect={send} />
              </ConversationEmptyState>
            </ThreadPrimitive.Empty>
            <ThreadPrimitive.Messages>
              {({ message }) => {
                const item = messagesById.get(message.id)
                return item ? (
                  <ChatMessage
                    message={item}
                    isStreaming={item.state === "writing"}
                  />
                ) : null
              }}
            </ThreadPrimitive.Messages>
            {status === "submitted" && (
              <div className="flex items-center gap-2 text-sm" role="status">
                <span
                  aria-hidden="true"
                  className="flex size-7 items-center justify-center rounded-lg bg-primary font-serif text-primary-foreground"
                >
                  h.
                </span>
                <Shimmer as="span">Harvey is thinking…</Shimmer>
              </div>
            )}
          </ConversationContent>
          {messages.length > 0 && (
            <ConversationDownload
              messages={messages.map(toUIMessage)}
              formatMessage={formatForDownload}
              filename="harvey-conversation.md"
              aria-label="Download conversation"
              disabled={isBusy}
            />
          )}
          <ConversationScrollButton aria-label="Scroll to latest message" />
        </Conversation>

        <div className="chat-column flex shrink-0 flex-col gap-3 pt-3 pb-4 sm:pb-6">
          {error && (
            <Alert variant="destructive">
              <AlertTitle className="flex items-center justify-between gap-2">
                Couldn’t finish this response
                <Button
                  variant="ghost"
                  size="icon-xs"
                  aria-label="Dismiss error"
                  onClick={clearError}
                >
                  <XIcon />
                </Button>
              </AlertTitle>
              <AlertDescription>{error.message}</AlertDescription>
            </Alert>
          )}
          <PromptForm status={status} onSubmit={send} onStop={stop} />
          <p className="text-center text-[11px] text-muted-foreground">
            Harvey can make mistakes. Check important details.
          </p>
        </div>
      </ThreadPrimitive.Root>
    </AssistantRuntimeProvider>
  )
}
