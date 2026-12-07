"use client"

import * as React from "react"
import {
  CheckIcon,
  CircleStopIcon,
  CopyIcon,
  TriangleAlertIcon,
} from "lucide-react"

import {
  Message,
  MessageAction,
  MessageActions,
  MessageContent,
  MessageResponse,
} from "@/components/ai-elements/message"
import { Shimmer } from "@/components/ai-elements/shimmer"
import {
  Tool,
  ToolContent,
  ToolHeader,
  ToolInput,
  ToolOutput,
} from "@/components/ai-elements/tool"
import { type ChatMessage as BackendMessage } from "@/lib/chat-stream"

import { Mascot } from "./brand"
import { useLanguage } from "@/lib/use-language"
import { messageSources, type ChatSource } from "@/lib/chat-sources"

export function ChatMessage({
  onRead,
  message,
  isStreaming = false,
}: {
  message: BackendMessage
  onRead: (source: ChatSource) => void
  isStreaming?: boolean
}) {
  const { t } = useLanguage()
  if (message.role === "user")
    return (
      <Message from="user">
        <MessageContent className="whitespace-pre-wrap">
          {message.text}
        </MessageContent>
      </Message>
    )
  return (
    <Message from="assistant" className="max-w-full">
      <div className="flex items-center gap-2 text-sm font-medium">
        <Mascot size={30} /> 9anounji
        <span className="ml-auto flex items-center gap-1 text-xs font-normal text-muted-foreground">
          {isStreaming ? (
            <Shimmer as="span" duration={1.5}>
              {t("Rédaction…", "جارٍ التحرير…")}
            </Shimmer>
          ) : message.state === "stopped" ? (
            <>
              <CircleStopIcon className="size-3" />
              {t("Interrompu", "متوقّف")}
            </>
          ) : message.state === "error" ? (
            <>
              <TriangleAlertIcon className="size-3" />
              {t("Incomplet", "غير مكتمل")}
            </>
          ) : null}
        </span>
      </div>
      {message.tools?.map((activity) => (
        <Tool key={activity.id} defaultOpen={activity.state !== "complete"}>
          <ToolHeader
            type="dynamic-tool"
            toolName={activity.name}
            title={
              activity.name === "web_search"
                ? t("Recherche sur le web", "بحث على الويب")
                : activity.name === "search_legal_documents"
                  ? t("Recherche dans les textes", "بحث في النصوص")
                  : activity.name
            }
            state={
              activity.state === "running"
                ? "input-available"
                : activity.state === "error"
                  ? "output-error"
                  : "output-available"
            }
          />
          <ToolContent>
            <ToolInput input={activity.input} />
            <ToolOutput output={activity.output} errorText={activity.error} />
          </ToolContent>
        </Tool>
      ))}
      {message.text && (
        <MessageContent className="w-full text-[15px] leading-7">
          <MessageResponse isAnimating={isStreaming}>
            {message.text}
          </MessageResponse>
        </MessageContent>
      )}
      {messageSources(message).map((s) => (
        <button
          className="citation-button"
          key={s.id}
          onClick={() => onRead(s)}
        >
          <span aria-hidden="true">↗ </span>
          <bdi>{s.title}</bdi>
        </button>
      ))}
      {!isStreaming && message.text && <CopyAction text={message.text} />}
    </Message>
  )
}

function CopyAction({ text }: { text: string }) {
  const { t } = useLanguage()
  const [copied, setCopied] = React.useState(false)

  React.useEffect(() => {
    if (!copied) return
    const timeout = setTimeout(() => setCopied(false), 2000)
    return () => clearTimeout(timeout)
  }, [copied])

  return (
    <MessageActions>
      <MessageAction
        tooltip={copied ? t("Copié", "تم النسخ") : t("Copier", "نسخ")}
        onClick={() => {
          navigator.clipboard
            .writeText(text)
            .then(() => setCopied(true))
            .catch(() => {})
        }}
      >
        {copied ? <CheckIcon /> : <CopyIcon />}
      </MessageAction>
    </MessageActions>
  )
}
