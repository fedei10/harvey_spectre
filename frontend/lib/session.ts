import { auth, clerkClient } from "@clerk/nextjs/server"
import { redirect } from "next/navigation"
import { remember } from "./remember"

type SessionUser = { id: string; role: "admin" | "user" }

// The token is verified on every request; only the role lookup is remembered,
// so a role change or deleted user takes up to a minute to apply.
// The backend waits 5 s for this answer: a second lookup starts well before.
const lookup = remember<SessionUser>(60_000, 1_500)

export async function sessionUser() {
  const { userId } = await auth()
  if (!userId) return null
  return lookup(userId, async () => {
    const user = await (await clerkClient()).users.getUser(userId)
    if (user.id !== userId) return null
    return { id: user.id, role: user.publicMetadata.role === "admin" ? "admin" : "user" }
  })
}

export async function requireSession() {
  const user = await sessionUser()
  if (!user) redirect("/login")
  return user
}
