import Link from "next/link"
import { notFound } from "next/navigation"
import { documents } from "@/lib/library"
import { choose, route, type Language } from "@/lib/language"
export default async function Reader({
  params,
  searchParams,
}: {
  params: Promise<{ lang: Language; id: string }>
  searchParams: Promise<{ edition?: string }>
}) {
  const { lang, id } = await params
  const { edition } = await searchParams
  const contentLang = edition === "ar" || edition === "fr" ? edition : lang
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  const example = id === "journal-officiel"
  const d = documents(contentLang).find((v) => v.id === id)
  if (!d && !example) notFound()
  return (
    <main className="content-wrap reader section" id="main-content">
      <Link className="btn light" href={route(lang, "bibliotheque")}>
        ← {t("Bibliothèque", "المكتبة")}
      </Link>
      <header>
        <span className="kicker">
          {t("Publications officielles", "المنشورات الرسمية")}
        </span>
        <h1>{d?.title || t("Journal officiel", "الرائد الرسمي")}</h1>
        <p>
          {d?.ref ||
            t(
              "Aperçu d’une fiche de lecture du JORT",
              "بطاقة توضيحية للرائد الرسمي"
            )}
        </p>
      </header>
      <div className="reader-grid">
        <article className="panel">
          <span className="kicker">
            {t("Aperçu du document", "معاينة الوثيقة")}
          </span>
          <h2 lang={contentLang}>
            {d?.title ||
              t(
                "Journal officiel de la République tunisienne",
                "الرائد الرسمي للجمهورية التونسية"
              )}
          </h2>
          <p>
            {t(
              "Consultez la publication pour retrouver la référence dans son contexte.",
              "راجع المنشور للاطّلاع على المرجع في سياقه."
            )}
          </p>
          <div className="passage sage">
            <strong>
              {example
                ? t("Passage cité · Exemple", "المقطع المستشهد به · مثال")
                : t("Objet du texte", "موضوع النص")}
            </strong>
            <p dir="auto" lang={contentLang}>
              {d?.summary ||
                t(
                  "Dans cet exemple, la citation renvoie à la collection du JORT.",
                  "في هذا المثال، تحيل الإشارة إلى مجموعة الرائد الرسمي."
                )}
            </p>
          </div>
          {d && (
            <a
              className="btn outline"
              href={d.url}
              target="_blank"
              rel="noreferrer"
            >
              {t("Lire la publication", "قراءة المنشور")} ↗
            </a>
          )}
        </article>
        <aside className="panel blue">
          <span className="kicker">{t("Référence", "المرجع")}</span>
          <p>
            {d?.ref || "JORT"}
            {d && " · " + d.year}
          </p>
          <p>
            {t("Langues · Français / Arabe", "اللغات · العربية / الفرنسية")}
          </p>
          <Link className="btn light" href={route(lang, "assistant")}>
            {t("Retour à l’assistant", "العودة إلى المساعد")}
          </Link>
        </aside>
      </div>
    </main>
  )
}
