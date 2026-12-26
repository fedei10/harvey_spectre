"use server"
import { auth, clerkClient } from "@clerk/nextjs/server"
import { redirect } from "next/navigation"
import { backend } from "@/lib/backend"
import { chatReturn } from "@/lib/chat-return"

/** Returns true when saving failed; otherwise redirects to the chat. */
export async function saveProfile(lang: string, back: string, _failed: boolean, form: FormData) {
  const { userId } = await auth()
  if (!userId) redirect(chatReturn(lang, back))
  const profile = form.get("profile")
  // FastAPI validates the answers, so Clerk only ever receives a known profile.
  const saved = await backend("/v1/profile", {
    method: "PUT",
    body: JSON.stringify({
      profile,
      study_level: form.get("study_level"),
      goals: form.getAll("goals"),
    }),
  })
  if (!saved.ok) return true
  try {
    // Merged into the existing metadata: an admin role is kept.
    await (await clerkClient()).users.updateUserMetadata(userId, { publicMetadata: { profile } })
  } catch {
    return true // submitting again overwrites the same row
  }
  redirect(chatReturn(lang, back))
}
