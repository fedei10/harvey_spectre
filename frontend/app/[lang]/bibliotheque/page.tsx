import Link from "next/link"
import { ArrowUpRight, Search } from "lucide-react"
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
  const filtered = Boolean(
    query || filters.type || filters.year || filters.language
  )
  return (
    <main id="main-content" className="content-wrap library-page">
      <form action={path} className="library-form">
        <header className="library-intro blue">
          <p className="kicker">{t("Textes tunisiens", "نصوص تونسية")}</p>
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
        <aside className="filter-panel panel">
          <h3>{t("Filtres", "عوامل التصفية")}</h3>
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
          {filtered && (
            <Link href={path}>{t("Réinitialiser", "إعادة الضبط")}</Link>
          )}
        </aside>
        <section className="library-results">
          <h2>
            {filtered ? t("Textes", "النصوص") : t("Collections", "المجموعات")}
          </h2>
          {filtered ? (
            items.length ? (
              items.map((d) => (
                <Link
                  key={d.id}
                  href={path + "/" + d.id + "?edition=" + edition}
                  className="library-row panel"
                  lang={edition}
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
            groups.map((g) => (
              <Link
                key={g.id}
                href={path + "?type=" + g.id}
                className={`library-row ${g.tone}`}
              >
                <div>
                  <span className="kicker">{g.tag}</span>
                  <h3>{g.title}</h3>
                  <p>{g.description}</p>
                </div>
                <span className="btn light">{t("Ouvrir", "فتح")} ↗</span>
              </Link>
            ))
          )}
        </section>
      </form>
    </main>
  )
}
