import { redirect } from "next/navigation"
import { auth } from "@clerk/nextjs/server"
import { ChatWorkspace } from "@/components/chat-workspace"
import { route, type PageParams } from "@/lib/language"
export default async function Assistant({
  params,
  searchParams,
}: PageParams & {
  searchParams: Promise<{ q?: string | string[] }>
}) {
  const { lang } = await params
  const { q } = await searchParams
  const query = (Array.isArray(q) ? q[0] : q)?.slice(0, 500)
  if (!(await auth()).userId) {
    const back =
      route(lang, "assistant") +
      (query ? `?q=${encodeURIComponent(query)}` : "")
    redirect(
      `${route(lang, "sign-in")}?redirect_url=${encodeURIComponent(back)}`
    )
  }
  return <ChatWorkspace initialQuery={query} />
}
