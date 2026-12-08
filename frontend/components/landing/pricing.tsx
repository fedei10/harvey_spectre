import Link from "next/link"
import { ArrowUpRight } from "lucide-react"
import { choose, route } from "@/lib/language"

// ponytail: copy only. No billing yet; paid tiers show "bientôt" until checkout exists.
const plans = [
  {
    name: ["Gratuit", "مجاني"],
    price: ["0", "٠"],
    pitch: ["Pour découvrir 9anounji.", "لاكتشاف قانونجي."],
    perks: [
      ["Questions en français ou en arabe", "طرح الأسئلة بالعربية أو الفرنسية"],
      [
        "Réponses avec références à consulter",
        "إجابات مرفقة بمراجع للاطّلاع عليها",
      ],
      ["Accès à la bibliothèque juridique", "الوصول إلى المكتبة القانونية"],
    ],
  },
  {
    name: ["Essentiel", "أساسي"],
    price: ["5", "٥"],
    pitch: ["Pour un usage régulier.", "للاستعمال المنتظم."],
    perks: [
      ["Tout le forfait Gratuit", "كل مزايا الباقة المجانية"],
      ["Plus de questions chaque jour", "عدد أكبر من الأسئلة يومياً"],
      ["Historique des discussions conservé", "حفظ سجل المحادثات"],
    ],
    featured: true,
  },
  {
    name: ["Pro", "احترافي"],
    price: ["10", "١٠"],
    pitch: ["Pour les professionnels du droit.", "لمهنيي القانون."],
    perks: [
      ["Tout le forfait Essentiel", "كل مزايا الباقة الأساسية"],
      ["Questions sans limite quotidienne", "أسئلة دون حدّ يومي"],
      [
        "Choix du modèle d’IA et export des discussions",
        "اختيار نموذج الذكاء الاصطناعي وتصدير المحادثات",
      ],
    ],
  },
] as const

export function Pricing({ lang }: { lang: string }) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  const tr = ([fr, ar]: readonly [string, string]) => t(fr, ar)
  const tryLabel = t("Essayer 9anounji", "جرّب قانونجي")
  return (
    <section
      id="tarifs"
      className="pricing-9anounji"
      aria-labelledby="pricing-title"
    >
      <div className="pricing-intro">
        <h2 id="pricing-title">{t("Tarifs", "الأسعار")}</h2>
        <p>
          {t(
            "Commencez gratuitement. Passez à un forfait payant quand 9anounji devient un outil de travail.",
            "ابدأ مجاناً، وانتقل إلى باقة مدفوعة عندما يصبح قانونجي أداة عملك."
          )}
        </p>
        <Link href={route(lang, "bibliotheque")}>
          {t("Parcourir la bibliothèque", "تصفّح المكتبة")}{" "}
          <ArrowUpRight size={15} aria-hidden="true" />
        </Link>
      </div>
      <ul className="plans" role="list">
        {plans.map((plan) => {
          const free = plan.price[0] === "0"
          return (
            <li
              key={plan.name[0]}
              className="plan"
              data-featured={"featured" in plan || undefined}
            >
              {"featured" in plan && (
                <span className="plan-badge">{t("Recommandé", "موصى به")}</span>
              )}
              <h3>{tr(plan.name)}</h3>
              <p className="plan-pitch">{tr(plan.pitch)}</p>
              <p className="trial-price">
                {tr(plan.price)} <span>{t("TND", "د.ت.")}</span>
                {!free && (
                  <span className="plan-period">
                    {t(" / mois", " / شهرياً")}
                  </span>
                )}
              </p>
              <ul className="offer-list">
                {plan.perks.map((perk) => (
                  <li key={perk[0]}>{tr(perk)}</li>
                ))}
              </ul>
              {free ? (
                <Link href={route(lang, "chat")} className="btn slate">
                  {tryLabel} <ArrowUpRight aria-hidden="true" />
                </Link>
              ) : (
                <p className="plan-soon">{t("Bientôt disponible", "قريباً")}</p>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
