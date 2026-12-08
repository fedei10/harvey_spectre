"use client"
import { useState } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import {
  Check,
  History,
  MessageSquare,
  Pencil,
  Play,
  Plus,
  Trash2,
  X,
} from "lucide-react"
import { Chat } from "@/components/chat"
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { useLanguage } from "@/lib/use-language"
import { route } from "@/lib/language"
import { useConversations, type ConversationEntry } from "@/lib/conversations"

export function ChatWorkspace({
  userId,
  conversationId,
  isNew,
  initialQuery,
}: {
  userId: string
  conversationId: string
  /** True on /chat: the URL gets the id once the first message is sent. */
  isNew: boolean
  initialQuery?: string
}) {
  const { lang, t } = useLanguage()
  const router = useRouter()
  const { items, touch, rename, remove } = useConversations(userId)
  const [open, setOpen] = useState(false)

  function onSend(text: string) {
    touch(conversationId, text)
    // Keep this Chat mounted (it is streaming); only the address changes.
    if (isNew)
      window.history.replaceState(null, "", route(lang, `chat/${conversationId}`))
  }

  async function onDelete(entry: ConversationEntry) {
    const label = entry.title || t("cette discussion", "هذه المحادثة")
    if (!window.confirm(t(`Supprimer « ${label} » ?`, `حذف «${label}»؟`))) return
    const response = await fetch(
      `/api/conversations/${encodeURIComponent(entry.id)}`,
      { method: "DELETE" }
    ).catch(() => null)
    if (!response?.ok) {
      window.alert(t("La suppression a échoué.", "تعذّر الحذف."))
      return
    }
    remove(entry.id)
    if (entry.id === conversationId) router.push(route(lang, "chat"))
  }

  const history = (
    <>
      <Link className="btn slate" href={route(lang, "chat")} onClick={() => setOpen(false)}>
        <Plus size={16} aria-hidden="true" />
        {t("Nouvelle discussion", "محادثة جديدة")}
      </Link>
      <p className="kicker">{t("Récent", "المحادثات الأخيرة")}</p>
      <nav className="session-list" aria-label={t("Discussions", "المحادثات")}>
        {items.length === 0 && (
          <p className="session-empty">
            {t("Vos discussions apparaîtront ici.", "ستظهر محادثاتك هنا.")}
          </p>
        )}
        {items.map((entry) => (
          <SessionRow
            key={entry.id}
            entry={entry}
            active={entry.id === conversationId}
            onNavigate={() => setOpen(false)}
            onRename={(title) => rename(entry.id, title)}
            onDelete={() => onDelete(entry)}
          />
        ))}
      </nav>
      <Link className="history-demo" href={route(lang, "demo")}>
        <Play size={14} aria-hidden="true" />
        {t("Voir la démo", "شاهد العرض")}
      </Link>
    </>
  )
  return (
    <main id="main-content" className="assistant-workspace">
      <aside className="history-panel">{history}</aside>
      <div className="session-work">
        <div className="mobile-history">
          <Dialog open={open} onOpenChange={setOpen}>
            <DialogTrigger className="btn outline">
              <History aria-hidden="true" />
              {t("Historique", "السجل")}
            </DialogTrigger>
            <DialogContent>
              <DialogTitle>{t("Historique", "السجل")}</DialogTitle>
              {history}
            </DialogContent>
          </Dialog>
        </div>
        <div className="session-body">
          <Chat
            key={conversationId}
            conversationId={conversationId}
            restore={!isNew}
            onSend={onSend}
            initialQuery={isNew ? initialQuery : undefined}
          />
        </div>
      </div>
    </main>
  )
}

function SessionRow({
  entry,
  active,
  onNavigate,
  onRename,
  onDelete,
}: {
  entry: ConversationEntry
  active: boolean
  onNavigate: () => void
  onRename: (title: string) => void
  onDelete: () => void
}) {
  const { lang, t } = useLanguage()
  const [editing, setEditing] = useState(false)
  const title = entry.title || t("Nouvelle discussion", "محادثة جديدة")

  if (editing)
    return (
      <form
        className="session-row"
        onSubmit={(event) => {
          event.preventDefault()
          onRename(String(new FormData(event.currentTarget).get("title") ?? ""))
          setEditing(false)
        }}
      >
        <input
          name="title"
          defaultValue={entry.title}
          maxLength={72}
          dir="auto"
          autoFocus
          aria-label={t("Nom de la discussion", "اسم المحادثة")}
          onKeyDown={(event) => event.key === "Escape" && setEditing(false)}
        />
        <button type="submit" aria-label={t("Enregistrer", "حفظ")}>
          <Check size={15} aria-hidden="true" />
        </button>
        <button type="button" onClick={() => setEditing(false)} aria-label={t("Annuler", "إلغاء")}>
          <X size={15} aria-hidden="true" />
        </button>
      </form>
    )

  return (
    <div className="session-row" data-active={active || undefined}>
      <Link
        href={route(lang, `chat/${entry.id}`)}
        aria-current={active ? "page" : undefined}
        onClick={onNavigate}
      >
        <MessageSquare size={15} aria-hidden="true" />
        <span dir="auto">{title}</span>
      </Link>
      <button onClick={() => setEditing(true)} aria-label={t(`Renommer ${title}`, `إعادة تسمية ${title}`)}>
        <Pencil size={14} aria-hidden="true" />
      </button>
      <button onClick={onDelete} aria-label={t(`Supprimer ${title}`, `حذف ${title}`)}>
        <Trash2 size={14} aria-hidden="true" />
      </button>
    </div>
  )
}
