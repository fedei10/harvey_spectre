import { ArrowUpRight } from "lucide-react"
import styles from "./legal-reading.module.css"
import { choose } from "@/lib/language"

export function PlainLaw({ lang }: { lang: string }) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <section
      id="le-droit-en-clair"
      className={`section ${styles.reading}`}
      aria-labelledby="legal-reading-title"
    >
      <h2 id="legal-reading-title">
        {t("Le droit, en clair", "القانون ببساطة")}
      </h2>
      <p>
        {t(
          "À quoi reconnaît-on une agglomération sur la route ?",
          "كيف تعرف على الطريق أنّك تدخل موطن عمران؟"
        )}
      </p>
      <div className={styles.spread}>
        <div>
          <h3>{t("Dans le Code de la route", "في مجلة الطرقات")}</h3>
          <blockquote>
            {t(
              "« […] toute surface sur laquelle ont été bâtis des immeubles rapprochés et dont l’entrée et la sortie sont annoncées par une signalisation verticale […] »",
              "«هو كل مساحة شيدت عليها بنايات متقاربة ومعلن عن الدخول إليها والخروج منها بعلامة عمودية خاصة بذلك توضع بالطريق التي تعبرها أو تحاذيها.»"
            )}
          </blockquote>
        </div>
        <div className={styles.note}>
          <h3>{t("En langage simple", "بكلام أبسط")}</h3>
          <p>
            {t(
              "Les bâtiments se rapprochent. Un panneau au bord de la route indique où commence la zone habitée, un autre indique où elle se termine. C’est cette zone que le code appelle une « agglomération ».",
              "تتقارب المباني، وترى على جانب الطريق علامة تبيّن أين تبدأ المنطقة المسكونة، وأخرى تبيّن أين تنتهي. هذه المنطقة هي ما تسمّيه المجلة «موطن العمران»."
            )}
          </p>
        </div>
      </div>
      <footer className={styles.citation}>
        <cite>
          {t(
            "Code de la route, article premier · JORT n° 61 du 30 juillet 1999",
            "مجلة الطرقات، الفصل الأول · الرائد الرسمي عدد 61 بتاريخ 30 جويلية 1999"
          )}
        </cite>
        <a
          href={t(
            "https://www.mehat.gov.tn/wp-content/uploads/2024/02/ccloi.pdf#page=1",
            "https://9anoun.tn/kb/codes/code-route/code-route-article-1"
          )}
        >
          {t("Lire la page 1239 du JORT (PDF)", "اقرأ نصّ الفصل بالعربية")}
          <ArrowUpRight size={15} aria-hidden="true" />
        </a>
      </footer>
    </section>
  )
}
