import Link from "next/link"
import { Head, State } from "@/components/admin/parts"
import { adminData, formats, requireAdmin } from "@/lib/admin"
import { duration } from "@/lib/admin-format"
import { route, type PageParams } from "@/lib/language"

type System = {
  checked_at: string
  services: { name: string; ok: boolean; count: number | null; error: string | null; ms: number }[]
  containers: { name: string; memory?: number; cpu?: number }[]
  retrieval: {
    calls: number
    errors: number
    empty_results: number
    p50_ms: number | null
    p95_ms: number | null
    circuit: string
  } | null
}

export default async function AdminSystem({ params }: PageParams) {
  const { lang } = await params
  await requireAdmin(lang)
  const { t, number, when } = formats(lang)
  const data = await adminData<System>("system")
  const head = (
    <Head title={t("État du système", "حالة النظام")}>
      <Link className="btn outline" href={route(lang, "admin/system")} prefetch={false}>
        {t("Vérifier à nouveau", "إعادة الفحص")}
      </Link>
    </Head>
  )
  if (!data)
    return (
      <>
        {head}
        <div className="admin-empty" role="alert">
          <State kind="error">{t("Le serveur de l’assistant ne répond pas.", "خادم المساعد لا يستجيب.")}</State>
          <p>{t("Vérifiez que le conteneur harvey-backend est démarré.", "تأكد من تشغيل الحاوية harvey-backend.")}</p>
        </div>
      </>
    )
  const names: Record<string, [string, string]> = {
    search: [t("Index juridique", "فهرس النصوص"), t("Sans lui, l’assistant ne trouve aucune source.", "بدونه لا يجد المساعد أي مصدر.")],
    database: [t("Base de données", "قاعدة البيانات"), t("Discussions, avis et statistiques.", "المحادثات والتقييمات والإحصائيات.")],
    models: [t("Modèles de langage", "نماذج اللغة"), t("Rédigent les réponses.", "تكتب الإجابات.")],
    cache: [
      t("Limite de débit partagée", "حدّ الطلبات المشترك"),
      t("Facultative : sans elle, chaque serveur compte les requêtes lui-même.", "اختياري: بدونه يحتسب كل خادم الطلبات بنفسه."),
    ],
    monitoring: [t("Supervision", "المراقبة"), t("Alimente l’état des conteneurs.", "تغذّي حالة الحاويات.")],
  }
  const counts: Record<string, string> = { search: t("passages", "مقطع"), models: t("modèles", "نموذج") }
  const percent = (value?: number) => (value == null ? "—" : `${number(Math.round(value * 10) / 10)} %`)
  const { retrieval } = data
  return (
    <>
      {head}
      <p className="admin-note">{t(`Vérifié le ${when(data.checked_at)}.`, `تم الفحص في ${when(data.checked_at)}.`)}</p>
      <div className="admin-panel admin-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">{t("Service", "الخدمة")}</th>
              <th scope="col">{t("État", "الحالة")}</th>
              <th scope="col" className="num">{t("Contenu", "المحتوى")}</th>
              <th scope="col" className="num">{t("Réponse en", "زمن الاستجابة")}</th>
            </tr>
          </thead>
          <tbody>
            {data.services.map((s) => (
              <tr key={s.name}>
                <th scope="row">
                  {names[s.name]?.[0] ?? s.name}
                  <span className="admin-soft">{names[s.name]?.[1]}</span>
                </th>
                <td>
                  <State kind={s.ok ? "ok" : s.name === "cache" ? "warning" : "error"}>
                    {s.ok ? t("Disponible", "متاح") : t("Indisponible", "غير متاح")}
                  </State>
                  {s.error && <bdi className="admin-soft">{s.error}</bdi>}
                </td>
                <td className="num">{s.count == null ? "—" : `${number(s.count)} ${counts[s.name] ?? ""}`}</td>
                <td className="num">{duration(s.ms, lang)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="admin-pair">
        <section className="admin-panel">
          <h2>{t("Conteneurs", "الحاويات")}</h2>
          {data.containers.length === 0 ? (
            <p className="admin-hint">{t("Aucune mesure reçue de la supervision.", "لم ترد أي قياسات من المراقبة.")}</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th scope="col">{t("Nom", "الاسم")}</th>
                  <th scope="col" className="num">{t("Mémoire", "الذاكرة")}</th>
                  <th scope="col" className="num">{t("Processeur", "المعالج")}</th>
                </tr>
              </thead>
              <tbody>
                {data.containers.map((c) => (
                  <tr key={c.name}>
                    <th scope="row"><bdi>{c.name}</bdi></th>
                    <td className="num">{percent(c.memory)}</td>
                    <td className="num">{percent(c.cpu)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
        {retrieval && (
          <section className="admin-panel">
            <h2>{t("Recherche depuis le démarrage", "البحث منذ التشغيل")}</h2>
            <table>
              <tbody>
                {[
                  [t("Recherches", "عمليات البحث"), number(retrieval.calls)],
                  [t("Sans résultat", "دون نتيجة"), number(retrieval.empty_results)],
                  [t("En erreur", "أخطاء"), number(retrieval.errors)],
                  [t("Durée médiane", "وسيط المدة"), duration(retrieval.p50_ms, lang)],
                  [t("95 % en moins de", "95% في أقل من"), duration(retrieval.p95_ms, lang)],
                  [
                    t("Coupe-circuit", "قاطع الحماية"),
                    retrieval.circuit === "closed"
                      ? t("Au repos", "خامل")
                      : t("Déclenché : recherches suspendues", "مفعّل: البحث معلّق"),
                  ],
                ].map(([label, value]) => (
                  <tr key={label}>
                    <th scope="row">{label}</th>
                    <td className="num">{value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
      </div>
    </>
  )
}
