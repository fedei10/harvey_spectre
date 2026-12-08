import { ArrowUpRight } from "lucide-react"
import { Mascot } from "@/components/brand"
import { choose } from "@/lib/language"

export function About({ lang }: { lang: string }) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <section
      id="qui-est-9anounji"
      aria-labelledby="about-title"
      className="about-9anounji"
    >
      <div className="about-heading">
        <Mascot size={64} />
        <h2 id="about-title">{t("Qui est 9anounji ?", "من هو قانونجي؟")}</h2>
      </div>
      <div className="about-copy">
        <p>
          {t(
            "9anounji est un guide pour lire et comprendre le droit tunisien, en français comme en arabe.",
            "قانونجي دليل يساعدك على قراءة القانون التونسي وفهمه بالعربية والفرنسية."
          )}
        </p>
        <p>
          {t(
            "Vous avez reçu un courrier administratif, vous révisez un cours ou vous cherchez un décret précis ? Partez de vos propres mots. 9anounji vous aide à retrouver le texte, à le comprendre et à vérifier le passage cité.",
            "وصلتك مراسلة إدارية، أو تراجع درسًا، أو تبحث عن أمر بعينه؟ ابدأ بسؤال من صياغتك. يساعدك قانونجي على العثور على النص وفهمه والرجوع إلى المقطع المستشهد به."
          )}
        </p>
        <a href="#equipe">
          {t("Rencontrer l’équipe", "تعرّف على الفريق")}{" "}
          <ArrowUpRight size={15} aria-hidden="true" />
        </a>
      </div>
    </section>
  )
}
