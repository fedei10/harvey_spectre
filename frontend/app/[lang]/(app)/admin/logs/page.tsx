import Link from "next/link"
import { redirect } from "next/navigation"
import { Search as SearchIcon } from "lucide-react"
import { Head, State, Tabs, Unavailable } from "@/components/admin/parts"
import { adminData, formats, requireAdmin, type LogEvent, type Search } from "@/lib/admin"
import { duration, isRequestId } from "@/lib/admin-format"
import { detail, eventLabel, problem } from "@/lib/admin-labels"
import { route, type PageParams } from "@/lib/language"

const LIMIT = 50

export default async function AdminLogs({ params, searchParams }: PageParams & Search) {
  const { lang } = await params
  await requireAdmin(lang)
  const query = await searchParams
  const { t, clock, stamp } = formats(lang)
  const path = route(lang, "admin/logs")
  const id = typeof query.id === "string" ? query.id.trim() : ""
  if (isRequestId(id)) redirect(`${path}/${id}`)
  const views = [
    ["requests", t("Requêtes", "الطلبات")],
    ["failures", t("Requêtes en échec", "الطلبات الفاشلة")],
    ["incidents", t("Incidents", "الحوادث")],
  ]
  const view = views.find(([key]) => key === query.view)?.[0] ?? "requests"
  const before = typeof query.before === "string" && /^\d{19}$/.test(query.before) ? query.before : ""
  const data = await adminData<{ items: LogEvent[] }>(
    `logs?view=${view}&limit=${LIMIT}${before && `&before=${before}`}`
  )
  const last = data?.items.at(-1)
  return (
    <>
      <Head title={t("Journaux", "السجلات")}>
        <form className="admin-search" action={path}>
          <input
            name="id"
            defaultValue={id}
            dir="ltr"
            required
            aria-label={t("Identifiant de requête", "معرّف الطلب")}
            placeholder={t("Identifiant de requête", "معرّف الطلب")}
            aria-invalid={id ? true : undefined}
            aria-describedby={id ? "id-error" : undefined}
          />
          <button className="icon-button" aria-label={t("Ouvrir la requête", "فتح الطلب")}>
            <SearchIcon size={16} aria-hidden="true" />
          </button>
        </form>
      </Head>
      {id && (
        <p id="id-error" className="admin-hint" role="alert">
          {t(
            "Cet identifiant n’est pas valide. Il ressemble à 609a4e1b-c8ab-4815-941a-871fe6446df2.",
            "هذا المعرّف غير صالح. مثال على الصيغة: 609a4e1b-c8ab-4815-941a-871fe6446df2."
          )}
        </p>
      )}
      <Tabs
        label={t("Type d’événement", "نوع الحدث")}
        items={views.map(([key, text]) => ({ href: `${path}?view=${key}`, text, active: key === view }))}
      />
      {!data ? (
        <Unavailable lang={lang} what={t("Les journaux sont indisponibles.", "السجلات غير متاحة.")} />
      ) : data.items.length === 0 ? (
        <div className="admin-empty">
          <p>
            {view === "requests"
              ? t("Aucune requête sur ces 24 heures.", "لا توجد طلبات خلال هذه الـ24 ساعة.")
              : t("Rien à signaler sur ces 24 heures.", "لا شيء يستدعي الانتباه خلال هذه الـ24 ساعة.")}
          </p>
        </div>
      ) : (
        <div className="admin-panel admin-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">{t("Heure", "الوقت")}</th>
                <th scope="col">{t("Événement", "الحدث")}</th>
                <th scope="col">{t("Résultat", "النتيجة")}</th>
                <th scope="col" className="num">{t("Durée", "المدة")}</th>
                <th scope="col">{t("Requête", "الطلب")}</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((e) => {
                const kind = problem(e) ?? "ok"
                return (
                  <tr key={e.ts + e.event}>
                    <td className="nowrap"><bdi dir="ltr">{clock(stamp(e.ts))}</bdi></td>
                    <td>
                      {e.event !== "request" && <>{eventLabel(e.event, lang)} </>}
                      <bdi className="admin-soft">{detail(e, lang)}</bdi>
                    </td>
                    <td>
                      <State kind={kind}>
                        {kind === "ok"
                          ? t("Réussie", "ناجح")
                          : kind === "error"
                            ? t("Erreur", "خطأ")
                            : e.outcome === "interrupted"
                              ? t("Interrompue", "متوقف")
                              : t("À vérifier", "للمراجعة")}
                      </State>
                    </td>
                    <td className="num">{duration(e.event === "request" ? e.elapsed_ms : e.duration_ms, lang)}</td>
                    <td>
                      <Link href={`${path}/${e.request_id}`} dir="ltr" className="admin-id">
                        {e.request_id.slice(0, 8)}
                      </Link>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      <div className="admin-pager">
        {before && <Link className="btn outline" href={`${path}?view=${view}`}>{t("Les plus récents", "الأحدث")}</Link>}
        {last && data!.items.length === LIMIT && (
          <Link className="btn outline" href={`${path}?view=${view}&before=${last.ts}`}>
            {t("Plus anciens", "الأقدم")}
          </Link>
        )}
      </div>
      <p className="admin-note">
        {t(
          "Les journaux gardent 24 heures d’activité technique. Ils ne contiennent ni questions, ni réponses, ni identité.",
          "تحتفظ السجلات بـ24 ساعة من النشاط التقني، دون أسئلة أو إجابات أو هويات."
        )}
      </p>
    </>
  )
}
