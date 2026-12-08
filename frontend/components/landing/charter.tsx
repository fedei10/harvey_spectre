import { choose } from "@/lib/language"

const charter = [
  {
    fr: "Citer les sources utilisées, avec un accès au texte original.",
    ar: "نذكر المصادر المستعملة مع إمكانية الاطلاع على النص الأصلي.",
  },
  {
    fr: "Distinguer les textes officiels des explications générées.",
    ar: "نفرّق بين النصوص الرسمية والشروح المُنشأة.",
  },
  {
    fr: "Signaler les incertitudes et les limites documentaires.",
    ar: "ننبّه إلى الشكوك وحدود المعلومات المتوفرة.",
  },
  {
    fr: "Ne jamais inventer de références juridiques.",
    ar: "لا نخترع مراجع قانونية أبداً.",
  },
  {
    fr: "Ne pas se substituer à un professionnel du droit.",
    ar: "لسنا بديلاً عن مختص في القانون.",
  },
] as const

export function Charter({ lang }: { lang: string }) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <section className="charter">
      <h2>{t("Le droit exige de la précision.", "القانون يتطلّب الدقة.")}</h2>
      <ul>
        {charter.map((c) => (
          <li key={c.fr} dir="auto">
            {t(c.fr, c.ar)}
          </li>
        ))}
      </ul>
      <p className="charter-sign">
        {t("9anounji — charte de transparence", "قانونجي — ميثاق الشفافية")}
      </p>
    </section>
  )
}
