import Link from "next/link"
import { ArrowLeft, ArrowUpRight, Download } from "lucide-react"
import { notFound } from "next/navigation"
import { library, type LibraryDocument } from "@/lib/library"
import { choose, route, type Language } from "@/lib/language"

export default async function Reader({
  params,
  searchParams,
}: {
  params: Promise<{ lang: Language; id: string }>
  searchParams: Promise<{ page?: string }>
}) {
  const { lang, id } = await params
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  const key = encodeURIComponent(id)
  const doc = await library<LibraryDocument>(`documents/${key}`)
  if (doc === "missing") notFound()
  if (!doc)
    return (
      <main className="content-wrap reader section" id="main-content">
        <p className="panel">
          {t(
            "La bibliothèque est momentanément indisponible. Réessayez dans un instant.",
            "المكتبة غير متاحة مؤقتاً. أعد المحاولة بعد لحظات."
          )}
        </p>
      </main>
    )
  const page = Math.min(
    Math.max(1, Math.trunc(Number((await searchParams).page)) || 1),
    Math.max(1, doc.pages)
  )
  const text = doc.has_pdf
    ? null
    : await library<{ text: string }>(`documents/${key}/pages/${page}`)
  const pdf = `/api/library/${key}/pdf`
  const here = route(lang, `bibliotheque/${key}`)
  return (
    <main className="content-wrap reader section" id="main-content">
      <Link className="btn light" href={route(lang, "bibliotheque")}>
        <ArrowLeft size={16} aria-hidden="true" />{" "}
        {t("Bibliothèque", "المكتبة")}
      </Link>
      <header>
        <span className="kicker">
          {doc.source === "jort"
            ? t("Publications officielles", "المنشورات الرسمية")
            : t("Circulaires et notes", "المناشير والمذكرات")}
        </span>
        <h1 lang={doc.lang} dir="auto">
          {doc.title}
        </h1>
        <p>
          {[doc.year, `${t("page", "صفحة")} ${page} / ${doc.pages}`]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </header>
      <div className="reader-grid">
        <article className="panel">
          {doc.has_pdf ? (
            <>
              <iframe
                key={page}
                className="pdf-frame"
                src={`${pdf}#page=${page}`}
                title={doc.title}
              />
              <p className="reader-actions">
                <a
                  className="btn slate"
                  href={`${pdf}#page=${page}`}
                  target="_blank"
                >
                  {t("Ouvrir le PDF", "فتح ملف PDF")}{" "}
                  <ArrowUpRight size={16} aria-hidden="true" />
                </a>
                <a className="btn outline" href={pdf} download={`${doc.key}.pdf`}>
                  {t("Télécharger", "تنزيل")}{" "}
                  <Download size={16} aria-hidden="true" />
                </a>
              </p>
            </>
          ) : (
            <>
              <h2>{t("Texte de la page", "نص الصفحة")}</h2>
              <p>
                {t(
                  "Le PDF de ce numéro n’est pas disponible ; voici sa transcription.",
                  "ملف PDF لهذا العدد غير متوفر؛ هذا نصه المستخرج."
                )}
              </p>
              <div className="passage sage page-text" lang={doc.lang} dir="auto">
                {text && text !== "missing" ? text.text : "—"}
              </div>
              <p className="reader-actions">
                {page > 1 && (
                  <Link className="btn outline" href={`${here}?page=${page - 1}`}>
                    {t("Page précédente", "الصفحة السابقة")}
                  </Link>
                )}
                {page < doc.pages && (
                  <Link className="btn outline" href={`${here}?page=${page + 1}`}>
                    {t("Page suivante", "الصفحة التالية")}
                  </Link>
                )}
              </p>
            </>
          )}
        </article>
        <aside className="panel blue">
          <span className="kicker">
            {doc.laws.length
              ? t("Textes de ce numéro", "نصوص هذا العدد")
              : t("Référence", "المرجع")}
          </span>
          {doc.laws.length > 0 && (
            <ul className="issue-laws">
              {doc.laws.map((law, i) => (
                <li key={i}>
                  <Link href={`${here}?page=${law.page}`} scroll={false}>
                    <span dir="auto" lang={doc.lang}>
                      {law.title}
                    </span>
                    <small>p. {law.page}</small>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {doc.url && (
            <p>
              <a href={doc.url} target="_blank" rel="noreferrer">
                {t("Source officielle", "المصدر الرسمي")}{" "}
                <ArrowUpRight size={14} aria-hidden="true" />
              </a>
            </p>
          )}
          <Link className="btn light" href={route(lang, "chat")}>
            {t("Interroger l’assistant", "اسأل المساعد")}
          </Link>
        </aside>
      </div>
    </main>
  )
}
