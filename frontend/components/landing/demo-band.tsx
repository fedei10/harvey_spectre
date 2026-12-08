import Link from "next/link"
import { Play } from "lucide-react"
import { choose, route } from "@/lib/language"

export function DemoBand({ lang }: { lang: string }) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <section className="demo-band">
      <h2>{t("Voir 9anounji en action", "شاهد قانونجي أثناء البحث")}</h2>
      <div className="demo-links">
        {(["fr", "ar"] as const).map((l) => (
          <Link key={l} href={route(l, "demo")} lang={l} className="demo-link">
            <i>
              <Play size={14} fill="currentColor" />
            </i>
            {l === "fr" ? "Démo en français" : "عرض بالعربية"}
          </Link>
        ))}
        <p>
          {t(
            "De la recherche juridique à l’explication sourcée.",
            "من البحث القانوني إلى الإجابة الموثّقة."
          )}
        </p>
      </div>
    </section>
  )
}
