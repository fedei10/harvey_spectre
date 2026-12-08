"use client"
import Link from "next/link"
import { useLanguage } from "@/lib/use-language"
import { route } from "@/lib/language"

export default function Error({
  error,
  retry,
}: {
  error: Error & { digest?: string }
  retry: () => void
}) {
  const { lang, t } = useLanguage()
  return (
    <main id="main-content" className="content-wrap section" role="alert">
      <p className="kicker">{t("Erreur", "خطأ")}</p>
      <h1>{t("Un problème est survenu", "حدث خطأ ما")}</h1>
      <p>
        {t(
          "La page n’a pas pu s’afficher. Réessayez dans un instant.",
          "تعذّر عرض الصفحة. أعد المحاولة بعد لحظات."
        )}
      </p>
      {error.digest && <small dir="ltr">{error.digest}</small>}
      <div className="actions">
        <button className="btn slate" onClick={() => retry()}>
          {t("Réessayer", "إعادة المحاولة")}
        </button>
        <Link className="btn outline" href={route(lang)}>
          {t("Accueil", "الرئيسية")}
        </Link>
      </div>
    </main>
  )
}
