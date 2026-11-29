import { auth, currentUser } from "@clerk/nextjs/server"
import { redirect } from "next/navigation"

export async function sessionUser() {
  const { userId } = await auth()
  if (!userId) return null
  const user = await currentUser()
  if (!user || user.id !== userId) return null
  return { id: user.id, role: user.publicMetadata.role === "admin" ? "admin" : "user" }
}

export async function requireSession() {
  const user = await sessionUser()
  if (!user) redirect("/login")
  return user
}
