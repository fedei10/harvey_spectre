import Link from "next/link"
import { ArrowLeft, ArrowUpRight } from "lucide-react"
import { choose, route, type PageParams } from "@/lib/language"
export default async function Demo({ params }: PageParams) {
  const { lang } = await params
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <main id="main-content" className="content-wrap section demo-page">
      <Link href={route(lang)} className="back">
        <ArrowLeft size={16} aria-hidden="true" /> {t("Accueil", "الرئيسية")}
      </Link>
      <p className="kicker">{t("Démonstration", "عرض توضيحي")}</p>
      <h1>
        {t(
          "Vérifier les modifications d’une loi",
          "التحقّق من تنقيحات القانون"
        )}
      </h1>
      <p>
        {t(
          "Exemple de conversation · Recherche dans le corpus et sur le web",
          "مثال لمحادثة · البحث في النصوص القانونية وعلى الويب"
        )}
      </p>
      <video
        controls
        playsInline
        preload="metadata"
        aria-label={t("Démonstration en français", "عرض بالعربية")}
        src={`/motion/9anounji-demo-${lang}.mp4`}
      />
      <div className="actions">
        <Link
          className="btn slate"
          href={route(lang, "bibliotheque/journal-officiel")}
        >
          {t("[1] Ouvrir le document", "[١] فتح الوثيقة")}{" "}
          <ArrowUpRight size={16} aria-hidden="true" />
        </Link>
        <Link className="btn outline" href={route(lang, "chat")}>
          {t("Poser une question", "اطرح سؤالاً")}
        </Link>
      </div>
    </main>
  )
}
