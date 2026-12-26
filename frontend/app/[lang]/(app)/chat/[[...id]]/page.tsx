import { notFound, redirect } from "next/navigation"
import { auth, currentUser } from "@clerk/nextjs/server"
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
  const back =
    route(lang, id ? `chat/${id[0]}` : "chat") +
    (query ? `?q=${encodeURIComponent(query)}` : "")
  const next = `?redirect_url=${encodeURIComponent(back)}`
  if (!userId) redirect(route(lang, "sign-in") + next)
  // A Clerk outage must not lock people out of the chat over a questionnaire.
  const user = await currentUser().catch(() => null)
  if (user && !user.publicMetadata.profile)
    redirect(route(lang, "onboarding") + next)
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
