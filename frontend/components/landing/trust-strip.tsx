import { choose } from "@/lib/language"

export function TrustStrip({ lang }: { lang: string }) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <p
      className="source-strip"
      aria-label={t("Sources consultées", "المصادر التي يتم الرجوع إليها")}
    >
      <span>{t("Journal officiel", "الرائد الرسمي")}</span>
      <i aria-hidden="true" />
      <span>{t("Codes", "المجلات")}</span>
      <i aria-hidden="true" />
      <span>{t("Décrets", "المراسيم")}</span>
      <i aria-hidden="true" />
      <span>{t("Textes réglementaires", "النصوص التنظيمية")}</span>
      <i aria-hidden="true" />
      <span>{t("Recherche web", "البحث على الويب")}</span>
    </p>
  )
}
