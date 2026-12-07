"use client"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { UserButton, useUser } from "@clerk/nextjs"
import { Languages } from "lucide-react"
import { Wordmark } from "./brand"
import { useLanguage } from "@/lib/use-language"
import { route } from "@/lib/language"

export function SiteHeader() {
  const { lang, t } = useLanguage()
  const path = usePathname()
  const page = path.split("/").slice(2).join("/")
  const { isSignedIn, user } = useUser()
  const alternate = lang === "ar" ? "fr" : "ar"
  // Keep Clerk's multi-step flows in their current locale until completion.
  const authPage = /^sign-(in|up)(\/|$)/.test(page)
  const sections = [
    ["", t("Accueil", "الرئيسية")],
    ["assistant", t("Assistant", "المساعد")],
    ["bibliotheque", t("Bibliothèque", "المكتبة")],
  ]
  return (
    <header className="site-head">
      <div className="nav-inner">
        <Link href={route(lang)} className="brand-home">
          <Wordmark />
        </Link>
        {!authPage && (
          <nav
            className="primary-nav"
            aria-label={t("Navigation principale", "التنقّل الرئيسي")}
          >
            {sections.map(([slug, label]) => (
              <Link
                key={slug}
                href={route(lang, slug)}
                aria-current={
                  page === slug || (slug && page.startsWith(slug + "/"))
                    ? "page"
                    : undefined
                }
              >
                {label}
              </Link>
            ))}
          </nav>
        )}
        <div className="nav-actions">
          <Link
            className="lang-link"
            href={route(alternate, authPage ? page.split("/")[0] : page)}
            lang={alternate}
          >
            <Languages size={15} />
            {t("العربية", "Français")}
          </Link>
          {!authPage &&
            (isSignedIn ? (
              <>
                {user?.publicMetadata.role === "admin" && (
                  <Link href={route(lang, "admin")}>
                    {t("Administration", "الإدارة")}
                  </Link>
                )}
                <UserButton />
              </>
            ) : (
              <>
                <Link className="sign-in-link" href={route(lang, "sign-in")}>
                  {t("Connexion", "دخول")}
                </Link>
                <Link
                  className="btn slate nav-join"
                  href={route(lang, "sign-up")}
                >
                  {t("Créer un compte", "إنشاء حساب")}
                </Link>
              </>
            ))}
        </div>
      </div>
    </header>
  )
}
