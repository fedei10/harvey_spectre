import Link from "next/link"
import { requireSession } from "@/lib/session"
import { UserButton } from "@clerk/nextjs"
import type { Metadata } from "next"

import { ChatWorkspace } from "@/components/chat-workspace"

export const metadata: Metadata = {
  title: "Harvey — Space to think",
  description: "A streaming assistant using FreeLLM API.",
}

export default async function Page() {
  const user = await requireSession()
  return <><nav aria-label="Account" className="flex items-center justify-end gap-4 px-4 text-sm">{user.role === "admin" && <Link href="/admin">Administration</Link>}<UserButton /></nav><ChatWorkspace /></>
}
