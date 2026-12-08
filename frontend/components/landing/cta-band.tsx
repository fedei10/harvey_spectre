import Link from "next/link"
import { ArrowUpRight } from "lucide-react"
import { choose, route } from "@/lib/language"

export function CtaBand({ lang }: { lang: string }) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <section className="cta-band" aria-labelledby="cta-title">
      <div>
        <h2 id="cta-title">
          {t(
            "Votre question mérite une réponse sourcée.",
            "سؤالك يستحق إجابة موثّقة."
          )}
        </h2>
        <p>
          {t(
            "Commencez gratuitement, en français ou en arabe.",
            "ابدأ مجاناً، بالعربية أو بالفرنسية."
          )}
        </p>
      </div>
      <div className="actions">
        <Link href={route(lang, "chat")} className="btn green">
          {t("Essayer 9anounji", "جرّب قانونجي")}{" "}
          <ArrowUpRight aria-hidden="true" />
        </Link>
        <Link href={route(lang, "bibliotheque")} className="btn outline">
          {t("Explorer les textes", "تصفّح النصوص")}
        </Link>
      </div>
    </section>
  )
}
