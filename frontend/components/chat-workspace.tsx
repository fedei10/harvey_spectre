"use client"

import { useState } from "react"
import { MessageSquareIcon, PanelLeftIcon, PlusIcon } from "lucide-react"

import { Chat } from "@/components/chat"
import { HarveyMark, SiteHeader } from "@/components/site-header"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"

import { cn } from "@/lib/utils"

type Session = { id: string; title?: string }

export function ChatWorkspace() {
  const [sessions, setSessions] = useState<Session[]>([{ id: "initial" }])
  const [activeId, setActiveId] = useState("initial")
  const [sidebarOpen, setSidebarOpen] = useState(false)

  function selectSession(id: string) {
    setActiveId(id)
    setSidebarOpen(false)
  }

  function newChat() {
    const id = crypto.randomUUID()
    setSessions((previous) => [{ id }, ...previous])
    selectSession(id)
  }

  function titleSession(id: string, message: string) {
    setSessions((previous) =>
      previous.map((session) =>
        session.id === id && !session.title
          ? { ...session, title: message.replace(/\s+/g, " ").slice(0, 72) }
          : session
      )
    )
  }

  const activeTitle = sessions.find((session) => session.id === activeId)?.title
  const sessionList = (
    <nav
      aria-label="Chat sessions"
      className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto"
    >
      {sessions.map((session) => (
        <Button
          key={session.id}
          variant={session.id === activeId ? "secondary" : "ghost"}
          aria-current={session.id === activeId ? "page" : undefined}
          className="session-row h-10 min-w-0 shrink-0 justify-start gap-3 rounded-xl px-3"
          title={session.title || "Untitled chat"}
          onClick={() => selectSession(session.id)}
        >
          <MessageSquareIcon data-icon="inline-start" aria-hidden="true" />
          <span className="truncate">{session.title || "Untitled chat"}</span>
        </Button>
      ))}
    </nav>
  )

  const sidebar = (
    <>
      <div className="px-2 pt-1">
        <HarveyMark />
      </div>
      <Button
        onClick={newChat}
        variant="outline"
        className="session-create h-10 w-full justify-start gap-3 rounded-xl px-3"
      >
        <PlusIcon data-icon="inline-start" /> New chat
      </Button>
      <div className="flex min-h-0 flex-1 flex-col gap-2">
        <h2 className="px-3 text-xs font-medium text-muted-foreground">
          Conversations
        </h2>
        {sessionList}
      </div>
    </>
  )

  return (
    <div className="chat-workspace flex min-h-0 flex-1 md:gap-2 md:p-2">
      <aside className="hidden w-60 shrink-0 flex-col gap-5 p-4 md:flex lg:w-64">
        {sidebar}
      </aside>
      <main
        id="main-content"
        aria-label="Conversation"
        className="flex min-w-0 flex-1 flex-col overflow-hidden bg-background md:rounded-3xl md:border md:border-border/70"
      >
        <SiteHeader
          title={activeTitle || "New chat"}
          sidebarControl={
            <Dialog open={sidebarOpen} onOpenChange={setSidebarOpen}>
              <DialogTrigger
                render={
                  <Button
                    variant="ghost"
                    size="icon"
                    className="-ml-2 shrink-0 md:hidden"
                  />
                }
                aria-label="Open chat sessions"
              >
                <PanelLeftIcon />
              </DialogTrigger>
              <DialogContent className="chat-sidebar-panel top-0 left-0 flex h-dvh w-72 max-w-[85vw] translate-x-0 translate-y-0 flex-col gap-5 rounded-none p-4 shadow-xl">
                <DialogTitle className="sr-only">Chats</DialogTitle>
                {sidebar}
              </DialogContent>
            </Dialog>
          }
        />
        {sessions.map((session) => (
          <div
            key={session.id}
            hidden={session.id !== activeId}
            className={cn(
              "min-h-0 flex-1 flex-col",
              session.id === activeId && "flex"
            )}
          >
            <Chat onSend={(message) => titleSession(session.id, message)} />
          </div>
        ))}
      </main>
    </div>
  )
}
