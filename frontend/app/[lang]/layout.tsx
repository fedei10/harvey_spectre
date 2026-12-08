import { ClerkProvider } from "@clerk/nextjs"
import { frFR } from "@clerk/localizations/fr-FR"
import { arSA } from "@clerk/localizations/ar-SA"
import { Amiri, Geist, Newsreader, Noto_Sans_Arabic } from "next/font/google"
import { redirect } from "next/navigation"
import type { Metadata } from "next"
import { TooltipProvider } from "@/components/ui/tooltip"
import { ThemeProvider } from "@/components/theme-provider"
import { choose, route, type Language } from "@/lib/language"
import { SiteHeader } from "@/components/site-header"
import "../globals.css"
import "../brand.css"

const geist = Geist({ subsets: ["latin"], variable: "--geist" })
const newsreader = Newsreader({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-display",
  axes: ["opsz"],
})
// Not preloaded: French pages never request Arabic display glyphs.
const amiri = Amiri({
  subsets: ["arabic"],
  weight: ["400", "700"],
  display: "swap",
  variable: "--font-amiri",
  preload: false,
})
// Arabic body text: self-hosted woff2 split by script, so it loads only
// where Arabic glyphs render.
const notoArabic = Noto_Sans_Arabic({
  subsets: ["arabic"],
  // Static 400/700 match the old Regular/Bold pair at a fraction of the variable font.
  weight: ["400", "700"],
  display: "swap",
  variable: "--font-noto-arabic",
  preload: false,
})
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
  // /xyz → /fr/xyz, which the catch-all turns into the localized 404.
  if (lang !== "fr" && lang !== "ar")
    redirect(route("fr", encodeURIComponent(lang)))
  const language = lang as Language
  return (
    <html
      lang={language}
      dir={language === "ar" ? "rtl" : "ltr"}
      className={`${geist.variable} ${newsreader.variable} ${amiri.variable} ${notoArabic.variable}`}
      // next-themes sets the theme class before hydration.
      suppressHydrationWarning
    >
      <body>
        <ClerkProvider
          dynamic
          localization={language === "ar" ? arSA : frFR}
          signInUrl={route(language, "sign-in")}
          signUpUrl={route(language, "sign-up")}
          signInFallbackRedirectUrl={route(language, "chat")}
          signUpFallbackRedirectUrl={route(language, "chat")}
          afterSignOutUrl={route(lang)}
          appearance={{
            variables: {
              colorPrimary: "#4A7C59",
              colorForeground: "#20394A",
              fontFamily: "inherit",
              borderRadius: "0.625rem",
            },
            elements: { card: "account-card", rootBox: "account-widget" },
          }}
        >
          <ThemeProvider>
            <TooltipProvider>
              <a href="#main-content" className="skip-link">
                {choose(language, "Aller au contenu", "انتقل إلى المحتوى")}
              </a>
              <SiteHeader />
              {children}
            </TooltipProvider>
          </ThemeProvider>
        </ClerkProvider>
      </body>
    </html>
  )
}
