import Link from "next/link"
import { CollectionGrid } from "@/components/collection-grid"
import {
  ArrowUpRight,
  ChevronDown,
  Search,
  SlidersHorizontal,
} from "lucide-react"
import { collections, documents } from "@/lib/library"
import { choose, route, type PageParams, type Language } from "@/lib/language"
type Filters = { q?: string; type?: string; year?: string; language?: string }
const normalize = (s: string) =>
  s
    .toLocaleLowerCase()
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replace(/[٠-٩]/g, (c) => String(c.charCodeAt(0) - 1632))
export default async function Library({
  params,
  searchParams,
}: PageParams & { searchParams: Promise<Filters> }) {
  const { lang } = await params
  const filters = await searchParams
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  const path = route(lang, "bibliotheque")
  const currentLanguage: Language = lang === "ar" ? "ar" : "fr"
  const groups = collections(currentLanguage)
  const edition: Language =
    filters.language === "ar" || filters.language === "fr"
      ? filters.language
      : currentLanguage
  const query = typeof filters.q === "string" ? filters.q.trim() : ""
  const items = documents(edition).filter((d) => {
    const variants = [...documents("fr"), ...documents("ar")].filter(
      (v) => v.id === d.id
    )
    return (
      (!filters.type || filters.type === d.group) &&
      (!filters.year || filters.year === d.year) &&
      normalize(
        variants
          .map((v) => [v.title, v.ref, v.year, v.summary].join(" "))
          .join(" ")
      ).includes(normalize(query))
    )
  })
  const filterCount = [filters.type, filters.year, filters.language].filter(
    Boolean
  ).length
  const filtered = Boolean(query || filterCount)
  const number = new Intl.NumberFormat(
    currentLanguage === "ar" ? "ar-TN" : "fr-TN"
  )
  return (
    <main id="main-content" className="content-wrap library-page">
      <form action={path} className="library-form">
        <header className="library-intro">
          <h1>{t("Bibliothèque juridique", "المكتبة القانونية")}</h1>
          <p>
            {t(
              "Recherchez un titre, un numéro de texte ou un mot-clé.",
              "ابحث بعنوان النص أو رقمه أو بكلمة مفتاحية."
            )}
          </p>
          <div className="search-row">
            <label>
              <Search size={18} />
              <input
                name="q"
                type="search"
                defaultValue={query}
                placeholder={t(
                  "Rechercher dans les textes…",
                  "ابحث في النصوص…"
                )}
                aria-label={t("Rechercher dans les textes", "البحث في النصوص")}
              />
            </label>
            <button className="btn green">{t("Rechercher", "بحث")}</button>
          </div>
        </header>
        <details className="library-filters" open={filterCount > 0}>
          <summary>
            <SlidersHorizontal size={17} aria-hidden="true" />
            {t("Filtres", "عوامل التصفية")}
            {filterCount > 0 && <span>({number.format(filterCount)})</span>}
            <ChevronDown size={16} aria-hidden="true" />
          </summary>
          <div className="filter-panel">
            {[
              [
                "type",
                t("Type de document", "نوع الوثيقة"),
                groups.map((g) => [g.id, g.title]),
              ],
              [
                "year",
                t("Année de publication", "سنة النشر"),
                ["2021", "1999"].map((v) => [v, v]),
              ],
              [
                "language",
                t("Langue du texte", "لغة النص"),
                [
                  ["fr", "Français"],
                  ["ar", "العربية"],
                ],
              ],
            ].map((row) => {
              const [key, title, options] = row as [
                keyof Filters,
                string,
                string[][],
              ]
              return (
                <label key={key}>
                  {title}
                  <select name={key} defaultValue={filters[key] || ""}>
                    <option value="">{t("Tous", "الكل")}</option>
                    {options.map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                </label>
              )
            })}
            <button className="btn outline">
              {t("Appliquer les filtres", "تطبيق التصفية")}
            </button>
          </div>
        </details>
        <section className="library-results">
          <div className="result-heading">
            <h2>
              {filtered ? t("Textes", "النصوص") : t("Collections", "المجموعات")}
              {filtered && <span> ({number.format(items.length)})</span>}
            </h2>
            {filtered && (
              <Link href={path}>{t("Effacer la recherche", "مسح البحث")}</Link>
            )}
          </div>
          {filtered ? (
            items.length ? (
              items.map((d) => (
                <Link
                  key={d.id}
                  href={path + "/" + d.id + "?edition=" + edition}
                  className="library-row panel"
                  lang={edition}
                  dir={edition === "ar" ? "rtl" : "ltr"}
                >
                  <div>
                    <span className="kicker">
                      {d.ref} · {d.year}
                    </span>
                    <h3>{d.title}</h3>
                    <p>{d.summary}</p>
                  </div>
                  <ArrowUpRight />
                </Link>
              ))
            ) : (
              <p className="panel">
                {t(
                  "Aucun texte ne correspond à ces filtres.",
                  "لا توجد نصوص تطابق عوامل التصفية."
                )}
              </p>
            )
          ) : (
            <CollectionGrid lang={currentLanguage} />
          )}
        </section>
      </form>
    </main>
  )
}
