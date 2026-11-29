import type { Metadata } from "next"

import { ChatWorkspace } from "@/components/chat-workspace"

export const metadata: Metadata = {
  title: "Harvey — Space to think",
  description: "A streaming assistant using FreeLLM API.",
}

export default function Page() {
  return <ChatWorkspace />
}
