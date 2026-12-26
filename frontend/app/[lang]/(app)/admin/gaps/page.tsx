import { Download } from "lucide-react"
import { Head, Period, Unavailable } from "@/components/admin/parts"
import { adminData, formats, requireAdmin, type Search } from "@/lib/admin"
import { periodOf } from "@/lib/admin-format"
import { signalLabel } from "@/lib/admin-labels"
import { route, type PageParams } from "@/lib/language"

type Gap = { signal: string; law: string; count: number; last_seen: string; question: string }

export default async function AdminGaps({ params, searchParams }: PageParams & Search) {
  const { lang } = await params
  await requireAdmin(lang)
  const days = periodOf((await searchParams).days)
  const { t, number, when } = formats(lang)
  const data = await adminData<{ items: Gap[] }>(`gaps?days=${days}`)
  return (
    <>
      <Head title={t("Lacunes du corpus", "ثغرات النصوص")}>
        <a className="btn outline" href={`/api/admin/export?kind=gaps&days=${days}`} download>
          <Download aria-hidden="true" />
          {t("Exporter en CSV", "تصدير CSV")}
        </a>
      </Head>
      <p className="admin-lede">
        {t(
          "Les questions auxquelles la base n’a pas su répondre seule, les plus fréquentes d’abord. Elles indiquent quels textes ajouter.",
          "الأسئلة التي لم تكفِ قاعدة النصوص للإجابة عنها، الأكثر تكرارًا أولًا. تدلّ على النصوص التي ينبغي إضافتها."
        )}
      </p>
      <Period lang={lang} path={route(lang, "admin/gaps")} days={days} />
      {!data ? (
        <Unavailable lang={lang} what={t("Les lacunes sont indisponibles.", "الثغرات غير متاحة.")} />
      ) : data.items.length === 0 ? (
        <div className="admin-empty">
          <p>{t("Aucune lacune relevée sur cette période.", "لم تُسجَّل أي ثغرة خلال هذه الفترة.")}</p>
        </div>
      ) : (
        <div className="admin-panel admin-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">{t("Question", "السؤال")}</th>
                <th scope="col">{t("Motif", "السبب")}</th>
                <th scope="col" className="num">{t("Fois", "المرات")}</th>
                <th scope="col">{t("Dernière fois", "آخر مرة")}</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((gap) => (
                <tr key={gap.signal + gap.law + gap.question}>
                  <th scope="row" className="admin-question">
                    {gap.law && <strong>{t("Loi n° ", "القانون عدد ")}<bdi dir="ltr">{gap.law}</bdi></strong>}
                    <span dir="auto">{gap.question}</span>
                  </th>
                  <td>{signalLabel(gap.signal, lang)}</td>
                  <td className="num">{number(gap.count)}</td>
                  <td className="nowrap">{when(gap.last_seen)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
