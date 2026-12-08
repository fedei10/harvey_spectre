"use client"

import * as React from "react"
import {
  ArrowUpRightIcon,
  CheckIcon,
  CircleStopIcon,
  CopyIcon,
  RefreshCwIcon,
  ThumbsDownIcon,
  ThumbsUpIcon,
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
import { toolSummary, toolTitle } from "@/lib/chat-tools"

export function ChatMessage({
  onRead,
  message,
  question,
  conversationId,
  onRegenerate,
  isStreaming = false,
}: {
  message: BackendMessage
  /** The user message this reply answers; sent along with feedback. */
  question?: string
  conversationId: string
  onRead: (source: ChatSource) => void
  /** Only set on the latest reply while nothing is running. */
  onRegenerate?: () => void
  isStreaming?: boolean
}) {
  const { t } = useLanguage()
  if (message.role === "user")
    return (
      <Message from="user">
        <MessageContent className="whitespace-pre-wrap" dir="auto">
          {message.text}
        </MessageContent>
        <Timestamp at={message.createdAt} className="ms-auto" />
      </Message>
    )
  const done = !isStreaming && message.text
  return (
    <Message from="assistant" className="max-w-full">
      <div className="flex items-center gap-2 text-sm font-medium">
        <Mascot size={30} /> 9anounji
        <Timestamp at={message.createdAt} />
        <span className="ms-auto flex items-center gap-1 text-xs font-normal text-muted-foreground">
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
      {message.tools?.map((activity) => {
        const summary = toolSummary(activity)
        return (
          <Tool key={activity.id} defaultOpen={activity.state === "error"}>
            <ToolHeader
              type="dynamic-tool"
              toolName={activity.name}
              title={t(...toolTitle(activity.name))}
              summary={summary ? t(...summary) : undefined}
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
        )
      })}
      {message.text && (
        <MessageContent className="w-full text-[15px] leading-7">
          <MessageResponse isAnimating={isStreaming}>{message.text}</MessageResponse>
        </MessageContent>
      )}
      {messageSources(message).map((s) => (
        <button className="citation-button" key={s.id} onClick={() => onRead(s)}>
          <ArrowUpRightIcon className="size-3.5 shrink-0" aria-hidden="true" />
          <bdi>{s.title}</bdi>
        </button>
      ))}
      {(done || onRegenerate) && (
        <MessageActions>
          {done && <CopyAction text={message.text} />}
          {onRegenerate && (
            <MessageAction
              tooltip={t("Régénérer", "إعادة التوليد")}
              onClick={onRegenerate}
            >
              <RefreshCwIcon />
            </MessageAction>
          )}
          {done && (
            <Feedback
              conversationId={conversationId}
              message={message}
              question={question}
            />
          )}
        </MessageActions>
      )}
    </Message>
  )
}

function Timestamp({ at, className = "" }: { at?: number; className?: string }) {
  const { lang } = useLanguage()
  if (!at) return null
  const date = new Date(at)
  return (
    <time
      dateTime={date.toISOString()}
      className={`text-xs font-normal text-muted-foreground opacity-0 transition-opacity group-focus-within:opacity-100 group-hover:opacity-100 motion-reduce:transition-none ${className}`}
    >
      {new Intl.DateTimeFormat(lang === "ar" ? "ar-TN" : "fr-TN", {
        hour: "2-digit",
        minute: "2-digit",
      }).format(date)}
    </time>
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
  )
}

function Feedback({
  conversationId,
  message,
  question,
}: {
  conversationId: string
  message: BackendMessage
  question?: string
}) {
  const { t } = useLanguage()
  const [rating, setRating] = React.useState<1 | -1 | null>(null)

  async function rate(value: 1 | -1) {
    if (rating === value) return
    const previous = rating
    setRating(value)
    const saved = await fetch("/api/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        conversation_id: conversationId,
        message_id: message.id,
        rating: value,
        question: question?.slice(0, 8000),
        answer: message.text.slice(0, 40000),
      }),
    })
      .then((response) => response.ok)
      .catch(() => false)
    if (!saved) setRating(previous)
  }

  return (
    <>
      <MessageAction
        tooltip={t("Réponse utile", "إجابة مفيدة")}
        aria-pressed={rating === 1}
        onClick={() => rate(1)}
      >
        <ThumbsUpIcon className={rating === 1 ? "fill-current" : undefined} />
      </MessageAction>
      <MessageAction
        tooltip={t("Réponse à améliorer", "إجابة تحتاج إلى تحسين")}
        aria-pressed={rating === -1}
        onClick={() => rate(-1)}
      >
        <ThumbsDownIcon className={rating === -1 ? "fill-current" : undefined} />
      </MessageAction>
    </>
  )
}
