"use client"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { useEffect, useState } from "react"
import { UserButton, useUser } from "@clerk/nextjs"
import { Languages } from "lucide-react"
import { ThemeToggle } from "./theme-toggle"
import { Wordmark } from "./brand"
import { useLanguage } from "@/lib/use-language"
import { route } from "@/lib/language"

export function SiteHeader() {
  const { lang, t } = useLanguage()
  const path = usePathname()
  const page = path.split("/").slice(2).join("/")
  const { isSignedIn, user } = useUser()
  const [scrolled, setScrolled] = useState(false)
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8)
    onScroll()
    window.addEventListener("scroll", onScroll, { passive: true })
    return () => window.removeEventListener("scroll", onScroll)
  }, [])
  // The chat is its own full-screen app; its sidebar carries these controls.
  if (/^(chat|admin)(\/|$)/.test(page)) return null
  const alternate = lang === "ar" ? "fr" : "ar"
  // Keep Clerk's multi-step flows in their current locale until completion.
  // Onboarding is the last step of signing up, so it gets the same bare header.
  const authPage = /^(sign-(in|up)|onboarding)(\/|$)/.test(page)
  const sections = [
    ["#qui-est-9anounji", t("À propos", "عن قانونجي")],
    ["bibliotheque", t("Bibliothèque", "المكتبة")],
    ["#tarifs", t("Tarifs", "الأسعار")],
  ]
  return (
    <header className="site-head" data-scrolled={scrolled || undefined}>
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
                href={
                  slug.startsWith("#") ? route(lang) + slug : route(lang, slug)
                }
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
          <ThemeToggle label={t("Changer de thème", "تغيير المظهر")} />
          <Link
            className="lang-link"
            href={route(alternate, authPage ? page.split("/")[0] : page)}
            lang={alternate}
          >
            <Languages size={15} />
            {t("العربية", "Français")}
          </Link>
          {!authPage && (
            <>
              {isSignedIn && user?.publicMetadata.role === "admin" && (
                <Link href={route(lang, "admin")}>
                  {t("Administration", "الإدارة")}
                </Link>
              )}
              {!isSignedIn && (
                <Link className="sign-in-link" href={route(lang, "sign-in")}>
                  {t("Connexion", "دخول")}
                </Link>
              )}
              {page !== "chat" && !page.startsWith("chat/") && (
                <Link className="btn slate nav-join" href={route(lang, "chat")}>
                  {t("Essayer 9anounji", "جرّب قانونجي")}
                </Link>
              )}
              {isSignedIn && <UserButton />}
            </>
          )}
        </div>
      </div>
    </header>
  )
}
