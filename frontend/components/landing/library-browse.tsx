import { Search } from "lucide-react"
import { CollectionGrid } from "@/components/collection-grid"
import { choose, route } from "@/lib/language"

export function LibraryBrowse({ lang }: { lang: string }) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <section className="section">
      <h2>{t("Parcourir les textes", "تصفّح النصوص")}</h2>
      <p>
        {t(
          "Accédez aux collections de la bibliothèque juridique.",
          "اكتشف مجموعات المكتبة القانونية."
        )}
      </p>
      <form
        className="reference-search"
        action={route(lang, "bibliotheque")}
        role="search"
        aria-label={t("Recherche par référence", "البحث بالمرجع")}
      >
        <label htmlFor="landing-reference">
          {t("Vous avez une référence ?", "هل لديك مرجع؟")}
        </label>
        <div>
          <input
            id="landing-reference"
            type="search"
            name="q"
            dir="auto"
            required
            placeholder={t("Ex. 99-71", "مثال: 99-71")}
          />
          <button type="submit">
            <Search size={17} aria-hidden="true" />
            {t("Rechercher", "بحث")}
          </button>
        </div>
      </form>
      <CollectionGrid lang={lang === "ar" ? "ar" : "fr"} />
    </section>
  )
}
