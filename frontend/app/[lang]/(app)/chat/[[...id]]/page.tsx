import { notFound, redirect } from "next/navigation"
import { auth } from "@clerk/nextjs/server"
import { ChatWorkspace } from "@/components/chat-workspace"
import { isConversationId } from "@/lib/backend"
import { route } from "@/lib/language"

export default async function ChatPage({
  params,
  searchParams,
}: {
  params: Promise<{ lang: string; id?: string[] }>
  searchParams: Promise<{ q?: string | string[] }>
}) {
  const { lang, id } = await params
  const { q } = await searchParams
  if (id && (id.length !== 1 || !isConversationId(id[0]))) notFound()
  const query = (Array.isArray(q) ? q[0] : q)?.slice(0, 500)
  const { userId } = await auth()
  if (!userId) {
    const back =
      route(lang, id ? `chat/${id[0]}` : "chat") +
      (query ? `?q=${encodeURIComponent(query)}` : "")
    redirect(
      `${route(lang, "sign-in")}?redirect_url=${encodeURIComponent(back)}`
    )
  }
  return (
    <ChatWorkspace
      userId={userId}
      // A new id per visit to /chat; the thread is created on first message.
      conversationId={id?.[0] ?? crypto.randomUUID()}
      isNew={!id}
      initialQuery={query}
    />
  )
}
