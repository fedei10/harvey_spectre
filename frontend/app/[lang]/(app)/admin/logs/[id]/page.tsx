import Link from "next/link"
import { notFound } from "next/navigation"
import { Head, State, Unavailable } from "@/components/admin/parts"
import { adminData, formats, requireAdmin, type LogEvent } from "@/lib/admin"
import { duration, isRequestId } from "@/lib/admin-format"
import { detail, eventLabel, problem } from "@/lib/admin-labels"
import { route } from "@/lib/language"

export default async function AdminTrace({ params }: { params: Promise<{ lang: string; id: string }> }) {
  const { lang, id } = await params
  await requireAdmin(lang)
  if (!isRequestId(id)) notFound()
  const { t, clock, stamp } = formats(lang)
  const data = await adminData<{ items: LogEvent[] }>(`logs/${id}`)
  // A start says nothing its result does not, once the result is there.
  const events = (data?.items ?? []).filter(
    (e, i, all) => e.event !== "tool_start" || !all.slice(i).some((r) => r.event === "tool_result" && r.tool === e.tool)
  )
  const total = Math.max(1, ...events.map((e) => e.elapsed_ms))
  return (
    <>
      <Head title={t("Détail d’une requête", "تفاصيل الطلب")}>
        <Link className="btn outline" href={route(lang, "admin/logs")}>
          {t("Tous les journaux", "كل السجلات")}
        </Link>
      </Head>
      <p className="admin-note">
        <bdi className="admin-id">{id}</bdi>
        {events[0] && <> · <bdi dir="ltr">{clock(stamp(events[0].ts))}</bdi></>}
      </p>
      {!data ? (
        <Unavailable lang={lang} what={t("Les journaux sont indisponibles.", "السجلات غير متاحة.")} />
      ) : events.length === 0 ? (
        <div className="admin-empty">
          <p>
            {t(
              "Aucun événement pour cet identifiant. Les journaux ne remontent qu’à 24 heures.",
              "لا توجد أحداث لهذا المعرّف. تحتفظ السجلات بآخر 24 ساعة فقط."
            )}
          </p>
        </div>
      ) : (
        <div className="admin-panel admin-scroll">
          <table className="trace">
            <thead>
              <tr>
                <th scope="col">{t("Étape", "المرحلة")}</th>
                <th scope="col" className="trace-col">{t(`Déroulé sur ${duration(total, lang)}`, `التسلسل على ${duration(total, lang)}`)}</th>
                <th scope="col" className="num">{t("Fin", "النهاية")}</th>
                <th scope="col" className="num">{t("Durée", "المدة")}</th>
              </tr>
            </thead>
            <tbody>
              {events.map((e) => {
                const kind = problem(e)
                const whole = e.event === "request" || e.event === "proxy"
                const length = whole ? e.elapsed_ms : e.duration_ms
                const start = Math.max(0, e.elapsed_ms - (length ?? 0))
                return (
                  <tr key={e.ts + e.event}>
                    <th scope="row">
                      {kind ? <State kind={kind}>{eventLabel(e.event, lang)}</State> : eventLabel(e.event, lang)}
                      <bdi className="admin-soft">{detail(e, lang)}</bdi>
                    </th>
                    <td className="trace-col" aria-hidden="true">
                      <span className="trace-track">
                        <i
                          data-kind={kind ?? undefined}
                          data-point={length == null || undefined}
                          style={{
                            insetInlineStart: `${(start / total) * 100}%`,
                            width: length == null ? undefined : `${(length / total) * 100}%`,
                          }}
                        />
                      </span>
                    </td>
                    <td className="num">{duration(e.elapsed_ms, lang)}</td>
                    <td className="num">{duration(length, lang)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
