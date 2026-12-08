import {
  CircleAlert,
  FileSearch,
  History,
  Landmark,
  Languages,
  Quote,
} from "lucide-react"
import { choose } from "@/lib/language"

const benefits = [
  {
    icon: Languages,
    fr: [
      "Vos mots suffisent",
      "Écrivez en français ou en arabe, comme vous parlez. 9anounji reformule la question en termes juridiques pour chercher dans les textes.",
    ],
    ar: [
      "كلماتك تكفي",
      "اكتب بالعربية أو بالفرنسية كما تتكلّم، ويعيد قانونجي صياغة سؤالك بمصطلحات قانونية للبحث في النصوص.",
    ],
  },
  {
    icon: Quote,
    fr: [
      "Chaque affirmation a sa source",
      "Les réponses citent la loi, l’article et le numéro du JORT. Un clic ouvre le passage cité.",
    ],
    ar: [
      "لكلّ معلومة مصدرها",
      "تذكر الإجابات القانون والفصل وعدد الرائد الرسمي، وبنقرة واحدة يُفتح المقطع المستشهد به.",
    ],
  },
  {
    icon: FileSearch,
    fr: [
      "L’article entier, pas un extrait",
      "Vous citez une référence ? 9anounji retrouve le texte exact et lit les articles voisins avant de répondre.",
    ],
    ar: [
      "الفصل كاملاً لا مقتطفاً",
      "تذكر مرجعاً؟ يعثر قانونجي على النص بعينه ويقرأ الفصول المجاورة قبل الإجابة.",
    ],
  },
  {
    icon: Landmark,
    fr: [
      "Vérifié sur les sites officiels",
      "Quand le corpus ne suffit pas, la recherche commence par legislation.tn, les sites gov.tn et celui de l’ARP.",
    ],
    ar: [
      "تحقّق من المواقع الرسمية",
      "عندما لا تكفي النصوص المفهرسة، يبدأ البحث بموقع legislation.tn ومواقع gov.tn وموقع مجلس نواب الشعب.",
    ],
  },
  {
    icon: History,
    fr: [
      "Reprenez où vous en étiez",
      "Chaque discussion garde sa propre adresse dans votre historique. Supprimez-la quand vous voulez.",
    ],
    ar: [
      "واصل من حيث توقفت",
      "تحتفظ كل محادثة برابطها الخاص في سجلّك، ويمكنك حذفها متى شئت.",
    ],
  },
  {
    icon: CircleAlert,
    fr: [
      "Il dit quand il ne sait pas",
      "Si les textes ne permettent pas de répondre, 9anounji le signale au lieu d’inventer une référence.",
    ],
    ar: [
      "يقول عندما لا يعرف",
      "إذا لم تسمح النصوص بالإجابة، ينبّه قانونجي إلى ذلك بدل أن يخترع مرجعاً.",
    ],
  },
] as const

export function Features({ lang }: { lang: string }) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <section className="section" aria-labelledby="features-title">
      <h2 id="features-title">
        {t("Des réponses que vous pouvez vérifier", "إجابات يمكنك التحقق منها")}
      </h2>
      <ul className="benefits" role="list">
        {benefits.map(({ icon: Icon, fr, ar }) => (
          <li key={fr[0]}>
            <Icon className="benefit-icon" size={22} aria-hidden="true" />
            <h3>{t(fr[0], ar[0])}</h3>
            <p>{t(fr[1], ar[1])}</p>
          </li>
        ))}
      </ul>
    </section>
  )
}
