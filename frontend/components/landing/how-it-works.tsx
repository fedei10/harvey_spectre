import { BookOpenCheck, MessageCircleQuestion, Search } from "lucide-react"
import { choose } from "@/lib/language"

const steps = [
  {
    icon: MessageCircleQuestion,
    fr: [
      "Posez votre question",
      "Décrivez votre situation en français ou en arabe, comme vous le feriez à un collègue.",
    ],
    ar: ["اطرح سؤالك", "صِف وضعك بالعربية أو الفرنسية، كما تفعل مع زميلك."],
  },
  {
    icon: Search,
    fr: [
      "9anounji recherche",
      "Dans le corpus juridique et sur le web, en parallèle, pour croiser les sources.",
    ],
    ar: [
      "يبحث قانونجي",
      "في المجموعة القانونية وعلى الويب في آن واحد لمقارنة المصادر.",
    ],
  },
  {
    icon: BookOpenCheck,
    fr: [
      "Réponse sourcée",
      "Chaque affirmation s’appuie sur des textes et des publications cités, que vous pouvez vérifier.",
    ],
    ar: [
      "إجابة موثّقة",
      "كل معلومة تستند إلى نصوص ومنشورات مُشار إليها ويمكنك التحقق منها.",
    ],
  },
] as const

export function HowItWorks({ lang }: { lang: string }) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <section className="section">
      <h2>{t("Comment ça marche", "كيف يعمل")}</h2>
      <p>
        {t(
          "De la question à la réponse sourcée, en trois temps.",
          "من السؤال إلى الإجابة الموثّقة في ثلاث خطوات."
        )}
      </p>
      <ol className="steps">
        {steps.map((s, i) => {
          const Icon = s.icon
          return (
            <li key={s.fr[0]} className="step">
              <span className="step-num" aria-hidden="true">
                {i + 1}
              </span>
              <h3>
                <span className="step-icon">
                  <Icon size={17} aria-hidden="true" />
                </span>
                {t(s.fr[0], s.ar[0])}
              </h3>
              <p>{t(s.fr[1], s.ar[1])}</p>
            </li>
          )
        })}
      </ol>
    </section>
  )
}
