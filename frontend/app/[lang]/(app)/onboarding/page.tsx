import type { Metadata } from "next"
import { currentUser } from "@clerk/nextjs/server"
import { redirect } from "next/navigation"
import { Mascot } from "@/components/brand"
import { OnboardingForm } from "@/components/onboarding-form"
import { choose, type PageParams } from "@/lib/language"
import { chatReturn } from "@/lib/chat-return"

export const metadata: Metadata = {
  title: "Bienvenue · مرحبًا",
  robots: { index: false },
}

export default async function OnboardingPage({
  params,
  searchParams,
}: PageParams & {
  searchParams: Promise<{ redirect_url?: string | string[] }>
}) {
  const { lang } = await params
  const back = chatReturn(lang, (await searchParams).redirect_url)
  const user = await currentUser()
  // The chat page sends visitors on to sign-in.
  if (!user || user.publicMetadata.profile) redirect(back)
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <main id="main-content" className="account-screen onboarding">
      <aside className="account-intro gradient">
        <h1>{t("Bienvenue sur 9anounji.", "مرحبًا بك في قانونجي.")}</h1>
        <Mascot size={118} />
        <p>
          {t(
            "Quelques questions avant de commencer. Vos réponses nous aident à savoir qui utilise 9anounji\u00a0; elles ne modifient pas les réponses de l’assistant.",
            "بعض الأسئلة قبل البدء. تساعدنا إجاباتك على معرفة مستعملي قانونجي، ولا تغيّر إجابات المساعد."
          )}
        </p>
      </aside>
      <OnboardingForm back={back} />
    </main>
  )
}
