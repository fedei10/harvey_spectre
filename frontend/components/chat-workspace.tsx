"use client"
import { useState } from "react"
import Link from "next/link"
import { History, MessageSquare, Plus, Play } from "lucide-react"
import { Chat } from "@/components/chat"
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { useLanguage } from "@/lib/use-language"
import { route } from "@/lib/language"

type Session = { id: string; title?: string }
export function ChatWorkspace({ initialQuery }: { initialQuery?: string }) {
  const { lang, t } = useLanguage()
  const [sessions, setSessions] = useState<Session[]>([{ id: "initial" }])
  const [active, setActive] = useState("initial")
  const [open, setOpen] = useState(false)
  function select(id: string) {
    setActive(id)
    setOpen(false)
  }
  function add() {
    const id = crypto.randomUUID()
    setSessions((s) => [{ id }, ...s])
    select(id)
  }
  function name(id: string, text: string) {
    setSessions((s) =>
      s.map((v) =>
        v.id === id && !v.title
          ? { ...v, title: text.replace(/\s+/g, " ").slice(0, 72) }
          : v
      )
    )
  }
  const history = (
    <>
      <button className="btn slate" onClick={add}>
        <Plus size={16} />
        {t("Nouvelle discussion", "محادثة جديدة")}
      </button>
      <p className="kicker">{t("Récent", "المحادثات الأخيرة")}</p>
      <nav className="session-list" aria-label={t("Discussions", "المحادثات")}>
        {sessions.map((s) => (
          <button
            key={s.id}
            aria-current={s.id === active ? "page" : undefined}
            onClick={() => select(s.id)}
          >
            <MessageSquare size={15} />
            <span dir="auto">
              {s.title || t("Nouvelle discussion", "محادثة جديدة")}
            </span>
          </button>
        ))}
      </nav>
      <Link className="history-demo" href={route(lang, "demo")}>
        <Play size={14} />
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
              <History />
              {t("Historique", "السجل")}
            </DialogTrigger>
            <DialogContent>
              <DialogTitle>{t("Historique", "السجل")}</DialogTitle>
              {history}
            </DialogContent>
          </Dialog>
        </div>
        {sessions.map((s) => (
          <div key={s.id} hidden={s.id !== active} className="session-body">
            <Chat
              onSend={(text) => name(s.id, text)}
              initialQuery={s.id === "initial" ? initialQuery : undefined}
            />
          </div>
        ))}
      </div>
    </main>
  )
}
