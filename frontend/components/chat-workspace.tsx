"use client"
import { useState } from "react"
import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"
import { UserButton, useUser } from "@clerk/nextjs"
import {
  Check,
  Languages,
  MessageSquare,
  PanelLeft,
  Pencil,
  Play,
  ShieldCheck,
  SquarePen,
  Trash2,
  X,
} from "lucide-react"
import { Chat } from "@/components/chat"
import { Wordmark } from "@/components/brand"
import { ThemeToggle } from "@/components/theme-toggle"
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog"
import { useLanguage } from "@/lib/use-language"
import { route } from "@/lib/language"
import { useConversations, type ConversationEntry } from "@/lib/conversations"

export function ChatWorkspace({
  userId,
  conversationId: pageId,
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
  const { user } = useUser()
  const path = usePathname()
  const [open, setOpen] = useState(false)
  // After onSend's replaceState, Next still has /chat mounted and reuses its id
  // when "new discussion" links back there, so each click brings its own.
  const [fresh, setFresh] = useState<string>()
  const conversationId = (isNew && fresh) || pageId
  const startNew = () => {
    setFresh(crypto.randomUUID())
    setOpen(false)
  }
  // ponytail: not persisted; store it in localStorage if people ask.
  const [collapsed, setCollapsed] = useState(false)
  const alternate = lang === "ar" ? "fr" : "ar"
  const toggleLabel = t(
    "Afficher ou masquer l’historique",
    "إظهار السجل أو إخفاؤه"
  )
  const toggle = () =>
    window.matchMedia("(max-width: 730px)").matches
      ? setOpen(true)
      : setCollapsed((value) => !value)

  function onSend(text: string) {
    touch(conversationId, text)
    // Keep this Chat mounted (it is streaming); only the address changes.
    if (isNew)
      window.history.replaceState(
        null,
        "",
        route(lang, `chat/${conversationId}`)
      )
  }

  async function onDelete(entry: ConversationEntry) {
    const label = entry.title || t("cette discussion", "هذه المحادثة")
    if (!window.confirm(t(`Supprimer « ${label} » ?`, `حذف «${label}»؟`)))
      return
    const response = await fetch(
      `/api/conversations/${encodeURIComponent(entry.id)}`,
      { method: "DELETE" }
    ).catch(() => null)
    if (!response?.ok) {
      window.alert(t("La suppression a échoué.", "تعذّر الحذف."))
      return
    }
    remove(entry.id)
    if (entry.id === conversationId) {
      startNew()
      router.push(route(lang, "chat"))
    }
  }

  const sidebar = (drawer: boolean) => (
    <>
      <div className="sidebar-top">
        <Link
          href={route(lang)}
          className="brand-home"
          aria-label={t("Accueil 9anounji", "الصفحة الرئيسية")}
        >
          <Wordmark />
        </Link>
        {!drawer && (
          <button
            type="button"
            className="icon-button"
            onClick={toggle}
            aria-label={toggleLabel}
            title={toggleLabel}
          >
            <PanelLeft className="flip-rtl" size={18} aria-hidden="true" />
          </button>
        )}
      </div>
      <Link
        className="sidebar-action"
        href={route(lang, "chat")}
        onClick={startNew}
      >
        <SquarePen size={16} aria-hidden="true" />
        {t("Nouvelle discussion", "محادثة جديدة")}
      </Link>
      <nav
        className="session-list"
        aria-label={t("Discussions récentes", "المحادثات الأخيرة")}
      >
        <p className="session-heading">{t("Récent", "المحادثات الأخيرة")}</p>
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
      <div className="sidebar-links">
        <Link className="sidebar-action" href={route(lang, "demo")}>
          <Play size={15} aria-hidden="true" />
          {t("Voir la démo", "شاهد العرض")}
        </Link>
        {user?.publicMetadata.role === "admin" && (
          <Link className="sidebar-action" href={route(lang, "admin")}>
            <ShieldCheck size={15} aria-hidden="true" />
            {t("Administration", "الإدارة")}
          </Link>
        )}
      </div>
      <div className="sidebar-foot">
        <UserButton />
        <span className="sidebar-user" dir="auto">
          {user?.fullName ||
            user?.username ||
            user?.emailAddresses[0]?.emailAddress}
        </span>
        <ThemeToggle label={t("Changer de thème", "تغيير المظهر")} />
        <Link
          className="icon-button"
          href={route(alternate, path.split("/").slice(2).join("/"))}
          lang={alternate}
          aria-label={t("العربية", "Français")}
          title={t("العربية", "Français")}
        >
          <Languages size={16} aria-hidden="true" />
        </Link>
      </div>
    </>
  )
  const leading = (
    <span className="chat-leading">
      <button
        type="button"
        className="icon-button sidebar-toggle"
        onClick={toggle}
        aria-label={toggleLabel}
        title={toggleLabel}
      >
        <PanelLeft className="flip-rtl" size={18} aria-hidden="true" />
      </button>
      <Link
        className="icon-button sidebar-new"
        href={route(lang, "chat")}
        onClick={startNew}
        aria-label={t("Nouvelle discussion", "محادثة جديدة")}
        title={t("Nouvelle discussion", "محادثة جديدة")}
      >
        <SquarePen size={17} aria-hidden="true" />
      </Link>
    </span>
  )
  return (
    <main
      id="main-content"
      className="assistant-workspace"
      data-sidebar={collapsed ? "closed" : "open"}
    >
      <aside
        className="history-panel"
        aria-label={t("Historique", "السجل")}
        inert={collapsed}
      >
        {sidebar(false)}
      </aside>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="history-drawer">
          <DialogTitle className="sr-only">
            {t("Historique", "السجل")}
          </DialogTitle>
          {sidebar(true)}
        </DialogContent>
      </Dialog>
      <div className="session-work">
        <div className="session-body">
          <Chat
            key={conversationId}
            conversationId={conversationId}
            restore={!isNew}
            onSend={onSend}
            initialQuery={isNew && !fresh ? initialQuery : undefined}
            leading={leading}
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
        <button
          type="button"
          onClick={() => setEditing(false)}
          aria-label={t("Annuler", "إلغاء")}
        >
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
      <button
        onClick={() => setEditing(true)}
        aria-label={t(`Renommer ${title}`, `إعادة تسمية ${title}`)}
      >
        <Pencil size={14} aria-hidden="true" />
      </button>
      <button
        onClick={onDelete}
        aria-label={t(`Supprimer ${title}`, `حذف ${title}`)}
      >
        <Trash2 size={14} aria-hidden="true" />
      </button>
    </div>
  )
}
