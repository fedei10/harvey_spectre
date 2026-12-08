import { choose } from "@/lib/language"

export function Team({ lang }: { lang: string }) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <section id="equipe" className="section">
      <p className="manifesto">
        {t(
          "Le droit concerne tout le monde. Sa compréhension aussi. Nous développons 9anounji pour rapprocher les citoyens tunisiens des textes qui régissent leur quotidien — dans leur langue, avec des sources qu’ils peuvent vérifier.",
          "القانون يخصّ الجميع، وفهمه أيضاً. نطوّر قانونجي لنبني جسرًا بين المواطنين التونسيين والنصوص التي تنظّم حياتهم — بلغتهم، وبمصادر يمكنهم التحقق منها."
        )}
      </p>
      <h2>{t("L’équipe", "الفريق")}</h2>
      <p>{t("Les créateurs de 9anounji", "مطوّرا قانونجي")}</p>
      <div className="team-grid">
        {[
          ["FB", "Fedi Bellakhel", t("Ingénieur IA", "مهندس ذكاء اصطناعي")],
          ["AK", "Ayhem Kooki", t("Développeur logiciel", "مطوّر برمجيات")],
        ].map(([initial, name, role]) => (
          <div key={initial} className="person-cell">
            <div className="person">
              <i>{initial}</i>
              <div>
                <strong dir="ltr">{name}</strong>
                <small>{role}</small>
              </div>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
