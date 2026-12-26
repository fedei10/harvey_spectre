"use client"
import { useEffect, useRef, useState, type ReactNode } from "react"
import {
  AssistantRuntimeProvider,
  ThreadPrimitive,
  useExternalStoreRuntime,
  type ThreadMessageLike,
} from "@assistant-ui/react"
import { BookOpen, RefreshCw, X } from "lucide-react"
import {
  Conversation,
  ConversationContent,
  ConversationDownload,
  ConversationEmptyState,
  ConversationScrollButton,
  ScrollOnSend,
} from "@/components/ai-elements/conversation"
import { ChatMessage, Citations } from "./chat-message"
import { PromptForm } from "./prompt-form"
import { Suggestions } from "./suggestions"
import { Mascot } from "./brand"
import { SourceReader, SourcesPanel } from "./sources-panel"
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "./ui/dialog"
import { Spinner } from "./ui/spinner"
import { useBackendChat } from "@/hooks/use-backend-chat"
import { useLanguage } from "@/lib/use-language"
import { messageSources, type ChatSource } from "@/lib/chat-sources"
import { chatErrorText } from "@/lib/chat-errors"
import type {
  ChatMessage as BackendMessage,
  TurnOptions,
} from "@/lib/chat-stream"

function toThreadMessage(m: BackendMessage): ThreadMessageLike {
  return {
    id: m.id,
    role: m.role,
    content: m.text,
    metadata: { custom: { state: m.state } },
  }
}
export function Chat({
  conversationId,
  restore,
  onSend,
  initialQuery,
  leading,
}: {
  conversationId: string
  restore: boolean
  onSend: (text: string) => void
  initialQuery?: string
  /** Sidebar controls the workspace puts at the start of the top bar. */
  leading?: ReactNode
}) {
  const { t } = useLanguage()
  const {
    messages,
    sendMessage,
    regenerate,
    status,
    stop,
    error,
    clearError,
    loading,
  } = useBackendChat(conversationId, restore)
  const busy = status !== "ready" || loading
  const [selected, setSelected] = useState<ChatSource | null>(null)
  const [mobileSources, setMobileSources] = useState(false)
  const send = (text: string, model?: string, options?: TurnOptions) => {
    if (busy || !text.trim()) return
    onSend(text)
    return sendMessage(text, model, options)
  }
  const sendRef = useRef(send)
  const sentQuery = useRef(false)
  useEffect(() => {
    sendRef.current = send
  })
  useEffect(() => {
    if (!initialQuery?.trim() || sentQuery.current) return
    const id = window.setTimeout(() => {
      sentQuery.current = true
      sendRef.current(initialQuery)
    }, 400)
    return () => window.clearTimeout(id)
  }, [initialQuery])
  const runtime = useExternalStoreRuntime({
    messages,
    convertMessage: toThreadMessage,
    isRunning: busy,
    onCancel: async () => stop(),
    onNew: async ({ content }) => {
      await send(
        content.flatMap((p) => (p.type === "text" ? [p.text] : [])).join("")
      )
    },
  })
  const sources = [
    ...new Map(messages.flatMap(messageSources).map((s) => [s.id, s])).values(),
  ]
  const onRead = (s: ChatSource) => {
    setMobileSources(false)
    setSelected(s)
  }
  const panel = <SourcesPanel sources={sources} onRead={onRead} />
  const items = new Map(messages.map((m, i) => [m.id, i]))
  const lastReply = messages.findLastIndex((m) => m.role === "assistant")
  const empty = !loading && messages.length === 0
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <Citations.Provider value={{ sources, onRead }}>
        <section className="chat-center" data-empty={empty || undefined}>
          <header className="chat-top">
            {leading}
            <div className="chat-heading">
              <h1>
                {t("Agent juridique IA", "مساعد قانوني بالذكاء الاصطناعي")}
              </h1>
              <p>
                {t(
                  "Corpus juridique · Recherche web · Réponses sourcées",
                  "بحث في النصوص القانونية وعلى الويب · إجابات موثّقة"
                )}
              </p>
            </div>
            {messages.length > 0 && (
              <ConversationDownload
                messages={messages.map((m) => ({
                  id: m.id,
                  role: m.role,
                  parts: [{ type: "text", text: m.text }],
                  metadata: m.state,
                }))}
                formatMessage={(m) =>
                  `## ${m.role === "user" ? t("Vous", "أنت") : "9anounji"}\n\n${m.parts.map((p) => (p.type === "text" ? p.text : "")).join("")}${["stopped", "error"].includes(String(m.metadata)) ? "\n\n" + t("Réponse incomplète.", "إجابة غير مكتملة.") : ""}`
                }
                filename="9anounji.md"
                aria-label={t("Télécharger la discussion", "تنزيل المحادثة")}
                disabled={busy}
                className="static shrink-0"
              />
            )}
            {sources.length > 0 && (
              <div className="mobile-sources">
                <Dialog open={mobileSources} onOpenChange={setMobileSources}>
                  <DialogTrigger className="btn outline">
                    <BookOpen />
                    {t("Sources", "المصادر")} ({sources.length})
                  </DialogTrigger>
                  <DialogContent className="max-h-[80dvh] overflow-auto">
                    <DialogTitle className="sr-only">
                      {t("Sources", "المصادر")}
                    </DialogTitle>
                    {panel}
                  </DialogContent>
                </Dialog>
              </div>
            )}
          </header>
          <ThreadPrimitive.Root className="chat-stage flex min-h-0 flex-1 flex-col">
            <Conversation className="chat-thread min-h-0">
              <ConversationContent className="chat-column">
                {loading && (
                  <p className="research-status" role="status">
                    <Spinner aria-hidden="true" />
                    {t("Chargement de la discussion…", "جارٍ تحميل المحادثة…")}
                  </p>
                )}
                {!loading && (
                  <ThreadPrimitive.Empty>
                    <ConversationEmptyState className="welcome">
                      <Mascot size={62} />
                      <h2>
                        {t("Quelle est votre question ?", "ما هو سؤالك؟")}
                      </h2>
                      <p>
                        {t(
                          "Recherchez un texte, un article ou une référence du JORT.",
                          "ابحث عن نص أو فصل أو مرجع في الرائد الرسمي."
                        )}
                      </p>
                      <Suggestions disabled={busy} onSelect={send} />
                    </ConversationEmptyState>
                  </ThreadPrimitive.Empty>
                )}
                <ThreadPrimitive.Messages>
                  {({ message }) => {
                    const i = items.get(message.id)
                    if (i === undefined) return null
                    const m = messages[i]
                    const asked = messages
                      .slice(0, i)
                      .findLast((p) => p.role === "user")
                    return (
                      <ChatMessage
                        message={m}
                        question={asked?.text}
                        conversationId={conversationId}
                        isStreaming={m.state === "writing"}
                        onRegenerate={
                          i === lastReply && !busy ? regenerate : undefined
                        }
                      />
                    )
                  }}
                </ThreadPrimitive.Messages>
                {status === "submitted" && (
                  <p className="research-status" role="status">
                    {t("9anounji prépare sa réponse…", "قانونجي يعدّ الإجابة…")}
                  </p>
                )}
              </ConversationContent>
              <ScrollOnSend
                sent={messages.filter((m) => m.role === "user").length}
              />
              <ConversationScrollButton
                aria-label={t("Dernier message", "آخر رسالة")}
              />
            </Conversation>
            <div className="composer-wrap">
              {error && (
                <div role="alert" className="chat-error">
                  <span>{t(...chatErrorText(error.message))}</span>
                  <span className="flex items-center gap-1">
                    {messages.some((m) => m.role === "user") && (
                      <button
                        className="btn outline"
                        onClick={() => {
                          clearError()
                          void regenerate()
                        }}
                      >
                        <RefreshCw size={14} aria-hidden="true" />
                        {t("Réessayer", "إعادة المحاولة")}
                      </button>
                    )}
                    <button
                      onClick={clearError}
                      aria-label={t("Fermer", "إغلاق")}
                    >
                      <X size={16} />
                    </button>
                  </span>
                </div>
              )}
              <PromptForm status={status} onSubmit={send} onStop={stop} />
              <small>
                {t(
                  "Vérifiez les références dans les publications officielles.",
                  "تحقّق من المراجع في المنشورات الرسمية."
                )}
              </small>
            </div>
          </ThreadPrimitive.Root>
        </section>
        {sources.length > 0 && <aside className="source-panel">{panel}</aside>}
        <SourceReader source={selected} onClose={() => setSelected(null)} />
      </Citations.Provider>
    </AssistantRuntimeProvider>
  )
}
