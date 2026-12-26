"use client"
import { useEffect, useRef } from "react"
import { ArrowUpRight, BookOpen, ExternalLink, X } from "lucide-react"
import { useLanguage } from "@/lib/use-language"
import { gazettePath, type ChatSource } from "@/lib/chat-sources"
import { route } from "@/lib/language"

export function SourcesPanel({
  sources,
  onRead,
}: {
  sources: ChatSource[]
  onRead: (s: ChatSource) => void
}) {
  const { t } = useLanguage()
  return (
    <>
      <h2>
        {t("Documents consultés", "الوثائق التي تم الرجوع إليها")}
        <span className="source-count">{sources.length}</span>
      </h2>
      {sources.length === 0 ? (
        <div className="sources-empty">
          <BookOpen size={23} />
          <p>
            {t(
              "Les sources de la recherche apparaîtront ici.",
              "ستظهر هنا المصادر التي يعثر عليها البحث."
            )}
          </p>
        </div>
      ) : (
        sources.map((s, i) => (
          <button className="source-card" key={s.id} onClick={() => onRead(s)}>
            <span className="source-meta">
              <span className="citation-number">{i + 1}</span>
              {s.url
                ? new URL(s.url).hostname
                : t("Corpus juridique", "المجموعة القانونية")}
            </span>
            <strong dir="auto">{s.title}</strong>
            <span dir="auto" className="excerpt">
              {s.excerpt}
            </span>
            <span className="source-open">
              {t("Ouvrir le document", "فتح الوثيقة")}{" "}
              <ArrowUpRight size={14} aria-hidden="true" />
            </span>
          </button>
        ))
      )}
    </>
  )
}
export function SourceReader({
  source,
  onClose,
}: {
  source: ChatSource | null
  onClose: () => void
}) {
  const { lang, t } = useLanguage()
  const gazette = gazettePath(source?.location, source?.pages)
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (source && !ref.current?.open) ref.current?.showModal()
    else if (!source && ref.current?.open) ref.current.close()
  }, [source])
  return (
    <dialog
      ref={ref}
      className="source-reader"
      onClose={onClose}
      aria-labelledby="source-heading"
    >
      {source && (
        <>
          <header>
            <span className="kicker">
              {t("Document source", "وثيقة المصدر")}
            </span>
            <button
              type="button"
              onClick={() => ref.current?.close()}
              aria-label={t("Fermer", "إغلاق")}
            >
              <X />
            </button>
          </header>
          <h2 id="source-heading" dir="auto">
            {source.title}
          </h2>
          <p dir="auto">{source.reference}</p>
          {source.excerpt && (
            <blockquote dir="auto" className="passage sage">
              {source.excerpt}
            </blockquote>
          )}
          <p dir="auto" className="source-location">
            {source.location}
            {source.pages && " · p. " + source.pages}
          </p>
          {!source.url && <small dir="auto">{source.id}</small>}
          {!source.url && gazette && (
            <a
              className="btn slate"
              target="_blank"
              href={route(lang, gazette)}
            >
              {t("Voir la page du JORT", "عرض صفحة الرائد الرسمي")}
              <ExternalLink size={16} />
            </a>
          )}
          {source.url && (
            <a
              className="btn slate"
              target="_blank"
              rel="noreferrer"
              href={source.url}
            >
              {t("Consulter la publication", "عرض المنشور")}
              <ExternalLink size={16} />
            </a>
          )}
        </>
      )}
    </dialog>
  )
}
