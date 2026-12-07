import { ClerkProvider } from "@clerk/nextjs"
import { frFR } from "@clerk/localizations/fr-FR"
import { arSA } from "@clerk/localizations/ar-SA"
import { Geist } from "next/font/google"
import { notFound } from "next/navigation"
import type { Metadata } from "next"
import { TooltipProvider } from "@/components/ui/tooltip"
import { choose, route, type Language } from "@/lib/language"
import { SiteHeader } from "@/components/site-header"
import "../globals.css"
import "../brand.css"

const geist = Geist({ subsets: ["latin"], variable: "--geist" })
export const metadata: Metadata = {
  title: { default: "9anounji · قانونجي", template: "%s · 9anounji" },
  description:
    "Assistant de recherche en droit tunisien · مساعد للبحث في القانون التونسي",
  icons: { icon: "/brand/mascot.svg" },
}

export default async function Layout({
  children,
  params,
}: {
  params: Promise<{ lang: string }>
  children: React.ReactNode
}) {
  const { lang } = await params
  if (lang !== "fr" && lang !== "ar") notFound()
  const language = lang as Language
  return (
    <html
      lang={language}
      dir={language === "ar" ? "rtl" : "ltr"}
      className={geist.variable}
    >
      <body>
        <ClerkProvider
          dynamic
          localization={language === "ar" ? arSA : frFR}
          signInUrl={route(language, "sign-in")}
          signUpUrl={route(language, "sign-up")}
          signInFallbackRedirectUrl={route(language, "assistant")}
          signUpFallbackRedirectUrl={route(language, "assistant")}
          afterSignOutUrl={route(lang)}
          appearance={{
            variables: {
              colorPrimary: "#4A7C59",
              colorForeground: "#20394A",
              fontFamily: "inherit",
              borderRadius: "0.55rem",
            },
            elements: { card: "account-card", rootBox: "account-widget" },
          }}
        >
          <TooltipProvider>
            <a href="#main-content" className="skip-link">
              {choose(language, "Aller au contenu", "انتقل إلى المحتوى")}
            </a>
            <SiteHeader />
            {children}
          </TooltipProvider>
        </ClerkProvider>
      </body>
    </html>
  )
}
