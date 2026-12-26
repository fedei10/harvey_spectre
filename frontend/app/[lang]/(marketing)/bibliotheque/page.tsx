import Link from "next/link"
import { CollectionGrid } from "@/components/collection-grid"
import {
  ArrowUpRight,
  ChevronDown,
  Search,
  SlidersHorizontal,
} from "lucide-react"
import {
  collections,
  library,
  type LibraryItem,
  type LibraryResults,
} from "@/lib/library"
import { choose, route, type PageParams, type Language } from "@/lib/language"
type Filters = {
  q?: string
  type?: string
  year?: string
  language?: string
  page?: string
}
const FIRST_YEAR = 1956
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
  const text = (value: unknown) =>
    typeof value === "string" ? value.trim() : ""
  const query = text(filters.q).slice(0, 200)
  const filterCount = [filters.type, filters.year, filters.language].filter(
    Boolean
  ).length
  const filtered = Boolean(query || filterCount)
  const search = new URLSearchParams()
  if (query) search.set("q", query)
  if (groups.some((g) => g.id === filters.type))
    search.set("type", text(filters.type))
  if (/^\d{4}$/.test(text(filters.year))) search.set("year", text(filters.year))
  if (filters.language === "fr" || filters.language === "ar")
    search.set("lang", filters.language)
  const current = Math.min(50, Math.max(1, Number(filters.page) || 1))
  const found = filtered
    ? await library<LibraryResults>(`search?${search}&page=${current}`)
    : null
  const results = found === "missing" ? null : found
  const items = results?.items ?? []
  const lastPage = results ? Math.ceil(results.total / results.page_size) : 1
  const pageLink = (page: number) => {
    const next = new URLSearchParams()
    for (const key of ["q", "type", "year", "language"] as const)
      if (text(filters[key])) next.set(key, text(filters[key]))
    next.set("page", String(page))
    return `${path}?${next}`
  }
  const years = Array.from(
    { length: new Date().getFullYear() - FIRST_YEAR + 1 },
    (_, i) => String(new Date().getFullYear() - i)
  )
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
                years.map((v) => [v, v]),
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
              {results && <span> ({number.format(results.total)}{results.total >= 1000 && "+"})</span>}
            </h2>
            {filtered && (
              <Link href={path}>{t("Effacer la recherche", "مسح البحث")}</Link>
            )}
          </div>
          {filtered ? (
            items.length ? (
              <>
                {items.map((item) => (
                  <ResultRow
                    key={item.id}
                    item={item}
                    lang={currentLanguage}
                    path={path}
                  />
                ))}
                {lastPage > 1 && (
                  <nav
                    className="library-pages"
                    aria-label={t("Pages de résultats", "صفحات النتائج")}
                  >
                    {current > 1 && (
                      <Link className="btn outline" href={pageLink(current - 1)}>
                        {t("Précédent", "السابق")}
                      </Link>
                    )}
                    <span>
                      {number.format(current)} / {number.format(lastPage)}
                    </span>
                    {current < lastPage && (
                      <Link className="btn outline" href={pageLink(current + 1)}>
                        {t("Suivant", "التالي")}
                      </Link>
                    )}
                  </nav>
                )}
              </>
            ) : (
              <p className="panel">
                {results
                  ? t(
                      "Aucun texte ne correspond à cette recherche.",
                      "لا توجد نصوص تطابق هذا البحث."
                    )
                  : t(
                      "La bibliothèque est momentanément indisponible. Réessayez dans un instant.",
                      "المكتبة غير متاحة مؤقتاً. أعد المحاولة بعد لحظات."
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

function ResultRow({
  item,
  lang,
  path,
}: {
  item: LibraryItem
  lang: Language
  path: string
}) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  const statute = item.kind !== "page"
  return (
    <Link
      href={`${path}/${item.key}?page=${item.page}`}
      className="library-row panel"
      prefetch={false}
    >
      <div>
        <span className="kicker">
          {[
            statute ? item.doc_title : item.year,
            `p. ${item.page}`,
            item.has_pdf ? "PDF" : t("Texte", "نص"),
          ]
            .filter(Boolean)
            .join(" · ")}
        </span>
        <h3 lang={item.lang} dir="auto">
          {item.title}
        </h3>
        {item.excerpt && (
          <p lang={item.lang} dir="auto">
            {item.excerpt}
          </p>
        )}
      </div>
      <ArrowUpRight />
    </Link>
  )
}
