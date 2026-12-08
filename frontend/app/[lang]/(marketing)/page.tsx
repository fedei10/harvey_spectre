import type { PageParams } from "@/lib/language"
import { Hero } from "@/components/landing/hero"
import { TrustStrip } from "@/components/landing/trust-strip"
import { About } from "@/components/landing/about"
import { Features } from "@/components/landing/features"
import { HowItWorks } from "@/components/landing/how-it-works"
import { PlainLaw } from "@/components/landing/plain-law"
import { DemoBand } from "@/components/landing/demo-band"
import { UseCases } from "@/components/landing/use-cases"
import { LibraryBrowse } from "@/components/landing/library-browse"
import { Charter } from "@/components/landing/charter"
import { Pricing } from "@/components/landing/pricing"
import { Faq } from "@/components/landing/faq"
import { Team } from "@/components/landing/team"
import { CtaBand } from "@/components/landing/cta-band"

export default async function Home({ params }: PageParams) {
  const { lang } = await params
  return (
    <main id="main-content" className="landing">
      <Hero lang={lang} />
      <div className="content-wrap">
        <TrustStrip lang={lang} />
        <About lang={lang} />
        <Features lang={lang} />
        <HowItWorks lang={lang} />
        <PlainLaw lang={lang} />
        <DemoBand lang={lang} />
        <UseCases lang={lang} />
        <LibraryBrowse lang={lang} />
        <Charter lang={lang} />
        <Pricing lang={lang} />
        <Faq lang={lang} />
        <Team lang={lang} />
        <CtaBand lang={lang} />
      </div>
    </main>
  )
}
