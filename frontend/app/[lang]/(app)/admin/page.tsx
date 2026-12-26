import Link from "next/link"
import { DayChart, Head, Period, Unavailable } from "@/components/admin/parts"
import { adminData, formats, requireAdmin, type Search } from "@/lib/admin"
import { duration, periodOf } from "@/lib/admin-format"
import { toolLabel } from "@/lib/admin-labels"
import { route, type PageParams } from "@/lib/language"

type Overview = {
  usage: { conversations: number; previous: number; users: number }
  turns: {
    total: number
    errors: number
    interrupted: number
    research: number
    documents: number
    median_ms: number | null
    p95_ms: number | null
    first_token_ms: number | null
    claims_checked: number
    claims_flagged: number
    checks: number
    checks_unavailable: number
    since: string | null
  }
  ratings: { up: number; down: number }
  series: { day: string; conversations: number; answers: number }[]
  tools: { tool: string; calls: number; failed: number }[] | null
  gaps: number
}

export default async function AdminOverview({ params, searchParams }: PageParams & Search) {
  const { lang } = await params
  await requireAdmin(lang)
  const days = periodOf((await searchParams).days)
  const { t, number, share, day, tick, when } = formats(lang)
  const data = await adminData<Overview>(`overview?days=${days}`)
  const head = (
    <Head title={t("Vue d’ensemble", "نظرة عامة")}>
      <Period lang={lang} path={route(lang, "admin")} days={days} />
    </Head>
  )
  if (!data)
    return (
      <>
        {head}
        <Unavailable lang={lang} what={t("Les statistiques sont indisponibles.", "الإحصائيات غير متاحة.")} />
      </>
    )
  const { usage, turns, ratings, series, tools, gaps } = data
  const finished = turns.total - turns.interrupted
  const rated = ratings.up + ratings.down
  const change = usage.conversations - usage.previous
  const figures = [
    [
      t("Discussions", "المحادثات"),
      number(usage.conversations),
      t(
        `${change >= 0 ? "+" : "−"}${number(Math.abs(change))} par rapport aux ${days} jours précédents`,
        `${change >= 0 ? "+" : "−"}${number(Math.abs(change))} مقارنة بالفترة السابقة`
      ),
    ],
    [
      t("Utilisateurs actifs", "المستخدمون النشطون"),
      number(usage.users),
      t("ont écrit pendant la période", "كتبوا خلال الفترة"),
    ],
    [
      t("Réponses abouties", "الإجابات المكتملة"),
      share(finished - turns.errors, finished),
      t(
        `${number(turns.errors)} en erreur, ${number(turns.interrupted)} arrêtées, sur ${number(turns.total)}`,
        `${number(turns.errors)} أخطاء و${number(turns.interrupted)} متوقفة من ${number(turns.total)}`
      ),
    ],
    [
      t("Temps de réponse médian", "وسيط زمن الإجابة"),
      duration(turns.median_ms, lang),
      t(`premier mot après ${duration(turns.first_token_ms, lang)}`, `أول كلمة بعد ${duration(turns.first_token_ms, lang)}`),
    ],
    [
      t("Avis positifs", "التقييمات الإيجابية"),
      share(ratings.up, rated),
      t(`sur ${number(rated)} avis`, `من ${number(rated)} تقييمات`),
    ],
  ]
  const quality = [
    [t("Affirmations contrôlées", "الادعاءات المراجَعة"), number(turns.claims_checked)],
    [
      t("Affirmations signalées comme non étayées", "ادعاءات غير مدعومة"),
      number(turns.claims_flagged) + (turns.claims_checked ? ` (${share(turns.claims_flagged, turns.claims_checked)})` : ""),
    ],
    [t("Contrôles indisponibles", "مراجعات تعذّرت"), number(turns.checks_unavailable)],
    [t("95 % des réponses en moins de", "95% من الإجابات في أقل من"), duration(turns.p95_ms, lang)],
    [t("Réponses en mode recherche", "إجابات بوضع البحث"), number(turns.research)],
    [t("Réponses sur un document joint", "إجابات حول وثيقة مرفقة"), number(turns.documents)],
  ]
  const points = (key: "conversations" | "answers") =>
    series.map((row) => ({ label: day(row.day), tick: tick(row.day), value: row[key] }))
  return (
    <>
      {head}
      <dl className="admin-figures">
        {figures.map(([label, value, note]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>
              {value}
              <small>{note}</small>
            </dd>
          </div>
        ))}
      </dl>
      <p className="admin-note">
        {turns.since
          ? t(`Les réponses sont comptées depuis le ${when(turns.since)}.`, `تُحتسب الإجابات منذ ${when(turns.since)}.`)
          : t(
              "Aucune réponse comptée pour l’instant : le suivi commence avec la prochaine question posée à l’assistant.",
              "لم تُحتسب أي إجابة بعد: يبدأ التتبع مع السؤال القادم."
            )}
      </p>
      <div className="admin-pair">
        <DayChart
          lang={lang}
          title={t("Nouvelles discussions par jour", "المحادثات الجديدة يوميًا")}
          unit={t("Discussions", "المحادثات")}
          points={points("conversations")}
        />
        <DayChart
          lang={lang}
          title={t("Réponses par jour", "الإجابات يوميًا")}
          unit={t("Réponses", "الإجابات")}
          points={points("answers")}
        />
      </div>
      <div className="admin-pair">
        <section className="admin-panel">
          <h2>{t("Qualité des réponses", "جودة الإجابات")}</h2>
          <table>
            <tbody>
              {quality.map(([label, value]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td className="num">{value}</td>
                </tr>
              ))}
              <tr>
                <th scope="row">
                  <Link href={`${route(lang, "admin/feedback")}?rating=down`}>{t("Avis négatifs à lire", "تقييمات سلبية للمراجعة")}</Link>
                </th>
                <td className="num">{number(ratings.down)}</td>
              </tr>
              <tr>
                <th scope="row">
                  <Link href={`${route(lang, "admin/gaps")}?days=${days}`}>{t("Lacunes du corpus", "ثغرات النصوص")}</Link>
                </th>
                <td className="num">{gaps >= 200 ? "200+" : number(gaps)}</td>
              </tr>
            </tbody>
          </table>
        </section>
        <section className="admin-panel">
          <h2>{t("Outils de l’agent, dernières 24 h", "أدوات الوكيل، آخر 24 ساعة")}</h2>
          {tools === null ? (
            <p className="admin-hint">{t("Les journaux ne répondent pas.", "السجلات لا تستجيب.")}</p>
          ) : tools.length === 0 ? (
            <p className="admin-hint">{t("Aucun outil utilisé depuis 24 heures.", "لم تُستخدم أي أداة منذ 24 ساعة.")}</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th scope="col">{t("Outil", "الأداة")}</th>
                  <th scope="col" className="num">{t("Appels", "الاستدعاءات")}</th>
                  <th scope="col" className="num">{t("Échecs", "الإخفاقات")}</th>
                </tr>
              </thead>
              <tbody>
                {tools.map((row) => (
                  <tr key={row.tool}>
                    <th scope="row">{toolLabel(row.tool, lang)}</th>
                    <td className="num">{number(row.calls)}</td>
                    <td className="num">{number(row.failed)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>
    </>
  )
}
