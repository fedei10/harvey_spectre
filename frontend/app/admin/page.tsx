import Link from "next/link"
import { redirect } from "next/navigation"
import { requireSession } from "@/lib/session"

export default async function AdminPage() {
  const user = await requireSession()
  if (user.role !== "admin") redirect("/")
  return <main id="main-content" className="mx-auto w-full max-w-xl p-8">
    <h1 className="text-2xl font-semibold">Administration</h1>
    <p className="my-4">Administrator access is active.</p>
    <Link href="/" className="underline">Back to conversations</Link>
  </main>
}
