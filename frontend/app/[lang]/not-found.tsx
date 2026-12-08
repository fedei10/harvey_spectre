"use client"
import Link from "next/link"
import { useLanguage } from "@/lib/use-language"
import { route } from "@/lib/language"

export default function NotFound() {
  const { lang, t } = useLanguage()
  return (
    <main id="main-content" className="content-wrap section">
      <p className="kicker">404</p>
      <h1>{t("Page introuvable", "الصفحة غير موجودة")}</h1>
      <p>
        {t(
          "Ce lien ne mène nulle part. Le texte que vous cherchez est peut-être dans la bibliothèque.",
          "هذا الرابط لا يؤدي إلى أي صفحة. ربما تجد النص الذي تبحث عنه في المكتبة."
        )}
      </p>
      <div className="actions">
        <Link className="btn slate" href={route(lang)}>
          {t("Accueil", "الرئيسية")}
        </Link>
        <Link className="btn outline" href={route(lang, "bibliotheque")}>
          {t("Bibliothèque", "المكتبة")}
        </Link>
      </div>
    </main>
  )
}
