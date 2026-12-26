import type { Metadata } from "next"
import { AdminNav } from "@/components/admin/nav"
import { requireAdmin } from "@/lib/admin"

export const metadata: Metadata = { title: "Administration · الإدارة", robots: { index: false } }

export default async function AdminLayout({
  children,
  params,
}: {
  children: React.ReactNode
  params: Promise<{ lang: string }>
}) {
  await requireAdmin((await params).lang)
  return (
    <div className="admin-shell">
      <AdminNav />
      <main id="main-content" className="admin-main">
        {children}
      </main>
    </div>
  )
}
