import Link from "next/link"
import { ArrowUpRight } from "lucide-react"
import { choose, route } from "@/lib/language"

type Pair = readonly [string, string]

const segments: { name: Pair; pitch: Pair; questions: Pair[] }[] = [
  {
    name: ["Particuliers", "الأفراد"],
    pitch: [
      "Un courrier administratif, un bail, un litige au travail : comprenez vos droits avant d’agir.",
      "مراسلة إدارية، عقد كراء، نزاع في العمل: افهم حقوقك قبل أن تتصرّف.",
    ],
    questions: [
      [
        "Puis-je contester un licenciement abusif ?",
        "هل يمكنني الاعتراض على فصل تعسفي من العمل؟",
      ],
      ["Quels sont mes droits en tant que locataire ?", "ما هي حقوقي كمستأجر؟"],
      [
        "Quels documents pour déclarer une naissance ?",
        "ما هي الوثائق المطلوبة لتسجيل مولود؟",
      ],
      [
        "Comment contester une contravention de circulation ?",
        "كيف أعترض على مخالفة سير؟",
      ],
    ],
  },
  {
    name: ["Étudiants", "الطلبة"],
    pitch: [
      "Révisez un cours en revenant au texte : la réponse cite l’article et sa publication.",
      "راجع دروسك بالعودة إلى النص: تذكر الإجابة الفصل وتاريخ نشره.",
    ],
    questions: [
      [
        "Quel est le délai de prescription des dettes ?",
        "ما هو الأجل المسقط للديون؟",
      ],
      [
        "Quelle différence entre une loi et un décret ?",
        "ما الفرق بين القانون والمرسوم؟",
      ],
    ],
  },
  {
    name: ["Professionnels", "المهنيون"],
    pitch: [
      "Retrouvez une référence précise et ses articles voisins sans parcourir le JORT page par page.",
      "اعثر على مرجع محدّد وفصوله المجاورة دون تصفّح الرائد الرسمي صفحة بصفحة.",
    ],
    questions: [
      [
        "Comment créer une SARL en Tunisie ?",
        "كيف أؤسّس شركة ذات مسؤولية محدودة في تونس؟",
      ],
      [
        "Que dit l’article premier de la loi n° 99-71 ?",
        "ماذا ينصّ الفصل الأول من القانون عدد 71 لسنة 1999؟",
      ],
    ],
  },
]

export function UseCases({ lang }: { lang: string }) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <section className="section" aria-labelledby="use-cases-title">
      <h2 id="use-cases-title">
        {t("Que souhaitez-vous savoir ?", "ماذا تريد أن تعرف؟")}
      </h2>
      <p>
        {t(
          "Choisissez une question pour la reprendre avec l’assistant.",
          "اختر سؤالاً لطرحه على المساعد."
        )}
      </p>
      <div className="segments">
        {segments.map((segment) => (
          <div key={segment.name[0]} className="segment">
            <h3>{t(...segment.name)}</h3>
            <p>{t(...segment.pitch)}</p>
            <ul role="list">
              {segment.questions.map((q) => (
                <li key={q[0]}>
                  <Link
                    className="ask-card"
                    href={`${route(lang, "chat")}?q=${encodeURIComponent(t(...q))}`}
                  >
                    <span className="ask-text" dir="auto">
                      {t(...q)}
                    </span>
                    <ArrowUpRight className="ask-arrow" aria-hidden="true" />
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  )
}
