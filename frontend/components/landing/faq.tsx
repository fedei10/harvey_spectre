import { ChevronDown } from "lucide-react"
import { choose } from "@/lib/language"

const questions = [
  {
    fr: [
      "9anounji remplace-t-il un avocat ?",
      "Non. 9anounji vous aide à trouver et à comprendre les textes. Pour une situation précise, surtout avant une démarche ou une procédure, consultez un professionnel du droit.",
    ],
    ar: [
      "هل يعوّض قانونجي المحامي؟",
      "لا. يساعدك قانونجي على إيجاد النصوص وفهمها. في وضعية محدّدة، خاصة قبل أي إجراء أو قضية، استشر مختصاً في القانون.",
    ],
  },
  {
    fr: [
      "D’où viennent les réponses ?",
      "D’un corpus de textes publiés au Journal officiel (lois, décrets, codes, textes réglementaires), complété au besoin par une recherche web qui privilégie les sites officiels. Chaque source est citée.",
    ],
    ar: [
      "من أين تأتي الإجابات؟",
      "من مجموعة نصوص منشورة في الرائد الرسمي (قوانين ومراسيم ومجلات ونصوص تنظيمية)، تُستكمل عند الحاجة ببحث على الويب يعطي الأولوية للمواقع الرسمية. ويُذكر كل مصدر.",
    ],
  },
  {
    fr: [
      "Les textes sont-ils à jour ?",
      "Pas toujours. Le corpus contient aussi des versions anciennes, et un texte publié a pu être modifié ou abrogé depuis. 9anounji indique la date de publication : vérifiez les modifications ultérieures.",
    ],
    ar: [
      "هل النصوص محيّنة؟",
      "ليس دائماً. تتضمّن المجموعة أيضاً نسخاً قديمة، وقد يكون نص منشور قد نُقّح أو أُلغي منذ ذلك الحين. يذكر قانونجي تاريخ النشر، فتحقّق من التنقيحات اللاحقة.",
    ],
  },
  {
    fr: [
      "Puis-je écrire en arabe ?",
      "Oui. Posez votre question en arabe ou en français : la réponse vient dans la langue de la question. La recherche se fait surtout dans des textes en français.",
    ],
    ar: [
      "هل يمكنني الكتابة بالعربية؟",
      "نعم. اطرح سؤالك بالعربية أو بالفرنسية، وتأتيك الإجابة بلغة السؤال. يجري البحث أساساً في نصوص بالفرنسية.",
    ],
  },
  {
    fr: [
      "Mes discussions sont-elles enregistrées ?",
      "Oui, elles sont liées à votre compte pour que vous puissiez les reprendre. Vous pouvez supprimer une discussion à tout moment depuis l’historique.",
    ],
    ar: [
      "هل تُحفظ محادثاتي؟",
      "نعم، تُربط بحسابك حتى تتمكّن من مواصلتها، ويمكنك حذف أي محادثة في أي وقت من السجل.",
    ],
  },
  {
    fr: [
      "Combien ça coûte ?",
      "L’essai est gratuit. Les forfaits Essentiel (5 TND par mois) et Pro (10 TND par mois) arrivent bientôt.",
    ],
    ar: [
      "كم يكلّف؟",
      "التجربة مجانية. الباقة الأساسية (5 د.ت. شهرياً) والباقة الاحترافية (10 د.ت. شهرياً) قريباً.",
    ],
  },
] as const

export function Faq({ lang }: { lang: string }) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <section id="faq" className="section faq" aria-labelledby="faq-title">
      <h2 id="faq-title">{t("Questions fréquentes", "أسئلة متكرّرة")}</h2>
      <div className="faq-list">
        {questions.map(({ fr, ar }) => (
          // One open at a time; plain <details> keeps it keyboard and reader friendly.
          <details key={fr[0]} name="faq">
            <summary>
              {t(fr[0], ar[0])}
              <ChevronDown
                className="faq-chevron"
                size={18}
                aria-hidden="true"
              />
            </summary>
            <p>{t(fr[1], ar[1])}</p>
          </details>
        ))}
      </div>
    </section>
  )
}
