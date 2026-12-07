import Link from "next/link"
import { redirect } from "next/navigation"
import { sessionUser } from "@/lib/session"
import { choose, route, type PageParams } from "@/lib/language"
export default async function Admin({ params }: PageParams) {
  const { lang } = await params
  const user = await sessionUser()
  if (!user)
    redirect(
      route(lang, "sign-in") +
        "?redirect_url=" +
        encodeURIComponent(route(lang, "admin"))
    )
  if (user.role !== "admin") redirect(route(lang, "assistant"))
  return (
    <main id="main-content" className="content-wrap section">
      <h1>{choose(lang, "Administration", "الإدارة")}</h1>
      <Link className="btn slate" href={route(lang, "assistant")}>
        {choose(lang, "Retour à l’assistant", "العودة إلى المساعد")}
      </Link>
    </main>
  )
}
