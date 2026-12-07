"use client"
import { useEffect, useRef, useState } from "react"
import {
  AssistantRuntimeProvider,
  ThreadPrimitive,
  useExternalStoreRuntime,
  type ThreadMessageLike,
} from "@assistant-ui/react"
import { BookOpen, X } from "lucide-react"
import {
  Conversation,
  ConversationContent,
  ConversationDownload,
  ConversationEmptyState,
  ConversationScrollButton,
} from "@/components/ai-elements/conversation"
import { ChatMessage } from "./chat-message"
import { PromptForm } from "./prompt-form"
import { Suggestions } from "./suggestions"
import { Mascot } from "./brand"
import { SourceReader, SourcesPanel } from "./sources-panel"
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "./ui/dialog"
import { useBackendChat } from "@/hooks/use-backend-chat"
import { useLanguage } from "@/lib/use-language"
import { messageSources, type ChatSource } from "@/lib/chat-sources"
import type { ChatMessage as BackendMessage } from "@/lib/chat-stream"

function toThreadMessage(m: BackendMessage): ThreadMessageLike {
  return {
    id: m.id,
    role: m.role,
    content: m.text,
    metadata: { custom: { state: m.state } },
  }
}
export function Chat({
  onSend,
  initialQuery,
}: {
  onSend: (text: string) => void
  initialQuery?: string
}) {
  const { t } = useLanguage()
  const { messages, sendMessage, status, stop, error, clearError } =
    useBackendChat()
  const busy = status !== "ready"
  const [selected, setSelected] = useState<ChatSource | null>(null)
  const [mobileSources, setMobileSources] = useState(false)
  const send = (text: string, model?: string) => {
    if (busy || !text.trim()) return
    onSend(text)
    return sendMessage(text, model)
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
  const items = new Map(messages.map((m) => [m.id, m]))
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <section className="chat-center">
        <header className="chat-top">
          <div>
            <h1>{t("Agent juridique IA", "مساعد قانوني بالذكاء الاصطناعي")}</h1>
            <p>
              {t(
                "Corpus juridique · Recherche web · Réponses sourcées",
                "بحث في النصوص القانونية وعلى الويب · إجابات موثّقة"
              )}
            </p>
          </div>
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
        </header>
        <ThreadPrimitive.Root className="flex min-h-0 flex-1 flex-col">
          <Conversation className="chat-thread min-h-0">
            <ConversationContent className="chat-column">
              <ThreadPrimitive.Empty>
                <ConversationEmptyState className="welcome">
                  <Mascot size={62} />
                  <h2>{t("Quelle est votre question ?", "ما هو سؤالك؟")}</h2>
                  <p>
                    {t(
                      "Recherchez un texte, un article ou une référence du JORT.",
                      "ابحث عن نص أو فصل أو مرجع في الرائد الرسمي."
                    )}
                  </p>
                  <Suggestions disabled={busy} onSelect={send} />
                </ConversationEmptyState>
              </ThreadPrimitive.Empty>
              <ThreadPrimitive.Messages>
                {({ message }) => {
                  const m = items.get(message.id)
                  return m ? (
                    <ChatMessage
                      message={m}
                      isStreaming={m.state === "writing"}
                      onRead={onRead}
                    />
                  ) : null
                }}
              </ThreadPrimitive.Messages>
              {status === "submitted" && (
                <p className="research-status" role="status">
                  {t("9anounji prépare sa réponse…", "قانونجي يعدّ الإجابة…")}
                </p>
              )}
            </ConversationContent>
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
              />
            )}
            <ConversationScrollButton
              aria-label={t("Dernier message", "آخر رسالة")}
            />
          </Conversation>
          <div className="composer-wrap">
            {error && (
              <div role="alert" className="chat-error">
                {error.message}
                <button onClick={clearError} aria-label={t("Fermer", "إغلاق")}>
                  <X size={16} />
                </button>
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
      <aside className="source-panel">{panel}</aside>
      <SourceReader source={selected} onClose={() => setSelected(null)} />
    </AssistantRuntimeProvider>
  )
}
