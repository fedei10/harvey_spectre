import { auth } from "@clerk/nextjs/server"
import { redirect } from "next/navigation"
import Link from "next/link"
import { Suspense } from "react"
import { SignIn, SignUp } from "@clerk/nextjs"
import { Mascot } from "./brand"
import { choose, route, type Language } from "@/lib/language"

export async function AccountScreen({
  lang,
  signup = false,
  returnTo,
}: {
  lang: Language
  signup?: boolean
  returnTo?: string | string[]
}) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  const assistant = route(lang, "chat")
  // Only same-site app paths: never follow an arbitrary redirect_url.
  const assistantReturn =
    typeof returnTo === "string" &&
    [assistant, route(lang, "admin")].some(
      (p) =>
        returnTo === p ||
        returnTo.startsWith(p + "?") ||
        returnTo.startsWith(p + "/")
    )
      ? returnTo
      : undefined
  if (assistantReturn && (await auth()).userId) redirect(assistantReturn)
  const nextAuthStep = assistantReturn
    ? "?redirect_url=" + encodeURIComponent(assistantReturn)
    : ""
  return (
    <main id="main-content" className="account-screen">
      <aside className="account-intro gradient">
        <h1>{t("Le droit à portée de question.", "القانون أقرب بسؤال.")}</h1>
        <Mascot size={118} />
        <Link href={route(lang, "bibliotheque")}>
          <span className="rule" />
          <h2>{t("Bibliothèque juridique", "المكتبة القانونية")}</h2>
          <p>
            {t(
              "Retrouvez les textes tunisiens et revenez à la source depuis chaque réponse.",
              "تصفّح النصوص التونسية وارجع إلى المصدر من كل إجابة."
            )}
          </p>
        </Link>
      </aside>
      <section className="account-form">
        {assistantReturn ? (
          <p className="assistant-login-notice">
            {t(
              "Connectez-vous pour discuter avec 9anounji. Après la connexion, vous accéderez directement à l’assistant.",
              "سجّل الدخول للتحدث مع قانونجي. بعد تسجيل الدخول ستنتقل إلى المساعد مباشرةً."
            )}
          </p>
        ) : (
          <p className="kicker">{t("Espace personnel", "الفضاء الشخصي")}</p>
        )}
        <Suspense>
          {signup ? (
            <SignUp
              path={route(lang, "sign-up")}
              signInUrl={route(lang, "sign-in") + nextAuthStep}
              forceRedirectUrl={assistantReturn}
              fallbackRedirectUrl={assistant}
            />
          ) : (
            <SignIn
              path={route(lang, "sign-in")}
              signUpUrl={route(lang, "sign-up") + nextAuthStep}
              forceRedirectUrl={assistantReturn}
              fallbackRedirectUrl={assistant}
            />
          )}
        </Suspense>
      </section>
    </main>
  )
}
