"use client"
import { useCallback, useEffect, useSyncExternalStore } from "react"

// The backend's conversation index is the source of truth, so history follows
// the user across devices. localStorage caches it per Clerk user for instant
// paint, and is the whole list when the backend has no Postgres (503).
export type ConversationEntry = { id: string; title: string; updatedAt: number }

const EVENT = "9anounji:conversations"
const LIMIT = 100
const EMPTY: ConversationEntry[] = []
let cache: { key: string; raw: string | null; items: ConversationEntry[] } = {
  key: "",
  raw: null,
  items: EMPTY,
}

function parse(raw: string | null): ConversationEntry[] {
  try {
    const value: unknown = JSON.parse(raw ?? "[]")
    return Array.isArray(value)
      ? value.filter(
          (v): v is ConversationEntry =>
            typeof v?.id === "string" &&
            typeof v?.title === "string" &&
            typeof v?.updatedAt === "number"
        )
      : EMPTY
  } catch {
    return EMPTY
  }
}

function snapshot(key: string) {
  const raw = localStorage.getItem(key)
  if (key !== cache.key || raw !== cache.raw)
    cache = { key, raw, items: parse(raw) }
  return cache.items
}

function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange)
  window.addEventListener(EVENT, onChange)
  return () => {
    window.removeEventListener("storage", onChange)
    window.removeEventListener(EVENT, onChange)
  }
}

export function useConversations(userId: string) {
  const key = `9anounji:conversations:${userId}`
  const items = useSyncExternalStore(
    subscribe,
    () => snapshot(key),
    () => EMPTY
  )
  const write = useCallback(
    (update: (items: ConversationEntry[]) => ConversationEntry[]) => {
      const next = update(snapshot(key))
        .sort((a, b) => b.updatedAt - a.updatedAt)
        .slice(0, LIMIT)
      try {
        localStorage.setItem(key, JSON.stringify(next))
      } catch {
        return // Storage full or blocked: the list is a convenience only.
      }
      window.dispatchEvent(new Event(EVENT))
    },
    [key]
  )

  useEffect(() => {
    const controller = new AbortController()
    fetch("/api/conversations", { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) return
        const rows: {
          conversation_id: string
          title: string
          updated_at: string
        }[] = await response.json()
        write(() =>
          rows.map((row) => ({
            id: row.conversation_id,
            title: row.title,
            updatedAt: Date.parse(row.updated_at) || 0,
          }))
        )
      })
      .catch(() => {}) // Offline or aborted: keep the cached list.
    return () => controller.abort()
  }, [write])

  return {
    items,
    /** Record activity; the first message becomes the title. */
    touch: (id: string, text?: string) =>
      write((list) => {
        const found = list.find((c) => c.id === id)
        const title =
          found?.title || (text ?? "").replace(/\s+/g, " ").trim().slice(0, 72)
        return [
          { id, title, updatedAt: Date.now() },
          ...list.filter((c) => c.id !== id),
        ]
      }),
    rename: (id: string, title: string) => {
      const clean = title.trim().slice(0, 72)
      if (!clean) return
      write((list) =>
        list.map((c) => (c.id === id ? { ...c, title: clean } : c))
      )
      // Best effort: without a backend index the local title is all there is.
      fetch(`/api/conversations/${encodeURIComponent(id)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: clean }),
      }).catch(() => {})
    },
    remove: (id: string) => write((list) => list.filter((c) => c.id !== id)),
  }
}
