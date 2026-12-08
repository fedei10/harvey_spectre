import Link from "next/link"
import { ArrowUpRight } from "lucide-react"
import { SampleDemo } from "@/components/sample-demo"
import { GITHUB_URL, GithubMark } from "@/components/site-footer"
import { choose, route } from "@/lib/language"

export function Hero({ lang }: { lang: string }) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  const tryLabel = t("Essayer 9anounji", "جرّب قانونجي")
  return (
    <section className="hero gradient">
      <div className="hero-copy">
        <h1>
          {t("Le droit tunisien,", "القانون التونسي،")}
          <br />
          {t("à portée de question.", "أقرب بسؤال.")}
        </h1>
        <p className="hero-lead">
          {t(
            "Posez votre question en français ou en arabe. 9anounji cherche dans les textes tunisiens et sur le web, puis vous explique la réponse, sources à l’appui.",
            "اطرح سؤالك حول القانون التونسي بالعربية أو الفرنسية. يبحث قانونجي في النصوص القانونية وعلى الويب ويشرح ما يجده بالاستناد إلى مصادره."
          )}
        </p>
        <div className="actions">
          <Link href={route(lang, "chat")} className="btn green">
            {tryLabel} <ArrowUpRight aria-hidden="true" />
          </Link>
          <Link href={route(lang, "bibliotheque")} className="btn light">
            {t("Explorer les textes", "تصفّح النصوص")}
          </Link>
        </div>
        <a
          className="hero-meta"
          href={GITHUB_URL}
          target="_blank"
          rel="noopener noreferrer"
        >
          <GithubMark />
          {t(
            "Open source — vos contributions sont les bienvenues",
            "مفتوح المصدر — مساهماتكم مرحّب بها"
          )}
        </a>
      </div>
      <SampleDemo />
    </section>
  )
}
