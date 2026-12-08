import Link from "next/link"
import {
  ArrowUpRight,
  BookOpenCheck,
  Library,
  MessageCircleQuestion,
  Play,
  Search,
} from "lucide-react"
import { Wordmark } from "@/components/brand"
import { SampleDemo } from "@/components/sample-demo"
import { collections } from "@/lib/library"
import { choose, route, type PageParams } from "@/lib/language"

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

const questions = [
  {
    fr: "Puis-je contester un licenciement abusif ?",
    ar: "هل يمكنني الاعتراض على فصل تعسفي من العمل؟",
  },
  {
    fr: "Quels sont mes droits en tant que locataire ?",
    ar: "ما هي حقوقي كمستأجر؟",
  },
  {
    fr: "Comment créer une SARL en Tunisie ?",
    ar: "كيف أؤسّس شركة ذات مسؤولية محدودة في تونس؟",
  },
  {
    fr: "Quel est le délai de prescription des dettes ?",
    ar: "ما هو الأجل المسقط للديون؟",
  },
  {
    fr: "Quels documents pour déclarer une naissance ?",
    ar: "ما هي الوثائق المطلوبة لتسجيل مولود؟",
  },
  {
    fr: "Comment contester une contravention de circulation ?",
    ar: "كيف أعترض على مخالفة سير؟",
  },
] as const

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

const GITHUB_URL = "https://github.com/fedei10/harvey_spectre"

function GithubMark({ size = 15 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="currentColor"
      aria-hidden="true"
    >
      <path d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.363 17.7 3.363 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12" />
    </svg>
  )
}

export default async function Home({ params }: PageParams) {
  const { lang } = await params
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <>
      <main id="main-content" className="landing">
        <section className="hero gradient">
          <div className="hero-copy">
            <h1>
              {t("Le droit tunisien,", "القانون التونسي،")}
              <br />
              {t("à portée de question.", "أقرب بسؤال.")}
            </h1>
            <p className="hero-lead">
              {t(
                "Posez votre question en français ou en arabe. 9anounji cherche dans les textes tunisiens et sur le web, puis vous explique la réponse, sources à l’appui.",
                "اطرح سؤالك حول القانون التونسي بالعربية أو الفرنسية. يبحث قانونجي في النصوص القانونية وعلى الويب ويشرح ما يجده بالاستناد إلى مصادره."
              )}
            </p>
            <div className="actions">
              <Link href={route(lang, "assistant")} className="btn green">
                {t("Poser une question", "اطرح سؤالاً")} <ArrowUpRight />
              </Link>
              <Link href={route(lang, "bibliotheque")} className="btn light">
                {t("Explorer les textes", "تصفّح النصوص")}
              </Link>
            </div>
            <a
              className="hero-meta"
              href={GITHUB_URL}
              target="_blank"
              rel="noopener noreferrer"
            >
              <GithubMark />
              {t(
                "Open source — vos contributions sont les bienvenues",
                "مفتوح المصدر — مساهماتكم مرحّب بها"
              )}
            </a>
          </div>
          <SampleDemo />
        </section>
        <div className="content-wrap">
          <p
            className="source-strip"
            aria-label={t(
              "Sources consultées",
              "المصادر التي يتم الرجوع إليها"
            )}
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
          <section className="section">
            <h2>{t("Que souhaitez-vous savoir ?", "ماذا تريد أن تعرف؟")}</h2>
            <p>
              {t(
                "Choisissez une question pour la reprendre avec l’assistant.",
                "اختر سؤالاً لطرحه على المساعد."
              )}
            </p>
            <div className="ask-grid">
              {questions.map((q) => (
                <Link
                  key={q.fr}
                  className="ask-card"
                  href={`${route(lang, "assistant")}?q=${encodeURIComponent(
                    t(q.fr, q.ar)
                  )}`}
                >
                  <span className="ask-text" dir="auto">
                    {t(q.fr, q.ar)}
                  </span>
                  <ArrowUpRight className="ask-arrow" aria-hidden="true" />
                </Link>
              ))}
            </div>
          </section>
          <section className="section">
            <h2>{t("Parcourir les textes", "تصفّح النصوص")}</h2>
            <p>
              {t(
                "Accédez aux collections de la bibliothèque juridique.",
                "اكتشف مجموعات المكتبة القانونية."
              )}
            </p>
            <form
              className="reference-search"
              action={route(lang, "bibliotheque")}
              role="search"
              aria-label={t("Recherche par référence", "البحث بالمرجع")}
            >
              <label htmlFor="landing-reference">
                {t("Vous avez une référence ?", "هل لديك مرجع؟")}
              </label>
              <div>
                <input
                  id="landing-reference"
                  type="search"
                  name="q"
                  dir="auto"
                  required
                  placeholder={t("Ex. 99-71", "مثال: 99-71")}
                />
                <button type="submit">
                  <Search size={17} aria-hidden="true" />
                  {t("Rechercher", "بحث")}
                </button>
              </div>
            </form>
            <div className="collection-grid">
              {collections(lang === "ar" ? "ar" : "fr").map((c) => (
                <div key={c.id} className="collection-cell">
                  <Link
                    className={`collection ${c.tone}`}
                    href={route(lang, "bibliotheque") + "?type=" + c.id}
                  >
                    <span className="kicker">{c.tag}</span>
                    <ArrowUpRight />
                    <h3>{c.title}</h3>
                    <p>{c.description}</p>
                  </Link>
                </div>
              ))}
            </div>
          </section>
          <section className="section">
            <h2>{t("Comment ça marche", "كيف يعمل")}</h2>
            <p>
              {t(
                "De la question à la réponse sourcée, en trois temps.",
                "من السؤال إلى الإجابة الموثّقة في ثلاث خطوات."
              )}
            </p>
            <div className="steps-grid">
              {steps.map((s, i) => {
                const Icon = s.icon
                return (
                  <div key={s.fr[0]} className="step-cell">
                    <div className="step">
                      <span className="step-num" aria-hidden="true">
                        {i + 1}
                      </span>
                      <span className="step-icon">
                        <Icon size={17} aria-hidden="true" />
                      </span>
                      <h3>{t(s.fr[0], s.ar[0])}</h3>
                      <p>{t(s.fr[1], s.ar[1])}</p>
                    </div>
                  </div>
                )
              })}
            </div>
          </section>
          <section className="demo-band">
            <h2>{t("Voir 9anounji en action", "شاهد قانونجي أثناء البحث")}</h2>
            <div className="demo-links">
              {(["fr", "ar"] as const).map((l) => (
                <Link
                  key={l}
                  href={route(l, "demo")}
                  lang={l}
                  className="demo-link"
                >
                  <i>
                    <Play size={14} fill="currentColor" />
                  </i>
                  {l === "fr" ? "Démo en français" : "عرض بالعربية"}
                </Link>
              ))}
              <p>
                {t(
                  "De la recherche juridique à l’explication sourcée.",
                  "من البحث القانوني إلى الإجابة الموثّقة."
                )}
              </p>
            </div>
          </section>
          <section className="charter">
            <p className="charter-kicker">
              {t("Notre engagement", "التزامنا")}
            </p>
            <h2>
              {t("Le droit exige de la précision.", "القانون يتطلّب الدقة.")}
            </h2>
            <ul>
              {charter.map((c) => (
                <li key={c.fr} dir="auto">
                  {t(c.fr, c.ar)}
                </li>
              ))}
            </ul>
            <p className="charter-sign">
              {t(
                "9anounji — charte de transparence",
                "قانونجي — ميثاق الشفافية"
              )}
            </p>
          </section>
          <section className="section">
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
                [
                  "FB",
                  "Fedi Bellakhel",
                  t("Ingénieur IA", "مهندس ذكاء اصطناعي"),
                ],
                [
                  "AK",
                  "Ayhem Kooki",
                  t("Développeur logiciel", "مطوّر برمجيات"),
                ],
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
          <section className="cta-band">
            <div>
              <h2>
                {t(
                  "Une question de droit tunisien ?",
                  "سؤال حول القانون التونسي؟"
                )}
              </h2>
              <p>
                {t(
                  "9anounji répond en français et en arabe, avec des sources à vérifier.",
                  "يجيب قانونجي بالعربية والفرنسية، مع مصادر يمكنك التحقق منها."
                )}
              </p>
            </div>
            <div className="actions">
              <Link href={route(lang, "assistant")} className="btn light">
                {t("Essayer gratuitement", "جرّبه مجاناً")} <ArrowUpRight />
              </Link>
              <Link href={route(lang, "bibliotheque")} className="btn outline">
                {t("Parcourir la bibliothèque", "تصفّح المكتبة")}
              </Link>
            </div>
          </section>
        </div>
      </main>
      <footer className="site-foot">
        <Link href={route(lang, "identite")}>
          <Wordmark />
        </Link>
        <span>
          <Library size={15} /> {t("Français · العربية", "العربية · Français")}
        </span>
        <a
          className="foot-github"
          href={GITHUB_URL}
          target="_blank"
          rel="noopener noreferrer"
        >
          <GithubMark size={14} />
          {t("Open source", "مفتوح المصدر")}
        </a>
      </footer>
    </>
  )
}
