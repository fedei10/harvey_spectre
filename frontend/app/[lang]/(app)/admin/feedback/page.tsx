import Link from "next/link"
import { Download } from "lucide-react"
import { Head, State, Tabs, Unavailable } from "@/components/admin/parts"
import { adminData, formats, requireAdmin, type Search } from "@/lib/admin"
import { route, type PageParams } from "@/lib/language"

type Feedback = {
  total: number
  items: { rating: 1 | -1; comment: string | null; question: string | null; answer: string | null; created_at: string }[]
}
const LIMIT = 20

export default async function AdminFeedback({ params, searchParams }: PageParams & Search) {
  const { lang } = await params
  await requireAdmin(lang)
  const query = await searchParams
  const { t, number, when } = formats(lang)
  const path = route(lang, "admin/feedback")
  const rating = query.rating === "up" || query.rating === "down" ? query.rating : ""
  const page = Math.min(500, Math.max(1, Math.trunc(Number(query.page)) || 1))
  const link = (r: string, p = 1) => `${path}?rating=${r}&page=${p}`
  const data = await adminData<Feedback>(
    `feedback?limit=${LIMIT}&offset=${(page - 1) * LIMIT}${rating && `&rating=${rating}`}`
  )
  return (
    <>
      <Head title={t("Avis des utilisateurs", "تقييمات المستخدمين")}>
        <a className="btn outline" href="/api/admin/export?kind=feedback" download>
          <Download aria-hidden="true" />
          {t("Exporter en CSV", "تصدير CSV")}
        </a>
      </Head>
      <Tabs
        label={t("Filtrer les avis", "تصفية التقييمات")}
        items={[
          ["", t("Tous", "الكل")],
          ["up", t("Positifs", "إيجابية")],
          ["down", t("Négatifs", "سلبية")],
        ].map(([key, text]) => ({ href: link(key), text, active: key === rating }))}
      />
      {!data ? (
        <Unavailable lang={lang} what={t("Les avis sont indisponibles.", "التقييمات غير متاحة.")} />
      ) : data.items.length === 0 ? (
        <div className="admin-empty">
          <p>
            {t(
              "Aucun avis ici. Ils arrivent quand un utilisateur note une réponse avec le pouce, sous le message.",
              "لا توجد تقييمات هنا. تظهر عندما يقيّم المستخدم إجابة بالإبهام أسفل الرسالة."
            )}
          </p>
        </div>
      ) : (
        <ul className="admin-panel admin-feed">
          {data.items.map((item, i) => (
            <li key={item.created_at + i}>
              <p className="admin-feed-top">
                <State kind={item.rating === 1 ? "ok" : "error"}>
                  {item.rating === 1 ? t("Positif", "إيجابي") : t("Négatif", "سلبي")}
                </State>
                <time dateTime={item.created_at}>{when(item.created_at)}</time>
              </p>
              <h2 dir="auto">{item.question || t("Question non enregistrée", "السؤال غير محفوظ")}</h2>
              {item.comment && <p dir="auto">{item.comment}</p>}
              {item.answer && (
                <details className="admin-details">
                  <summary>{t("Lire la réponse", "قراءة الإجابة")}</summary>
                  <p className="admin-answer" dir="auto">{item.answer}</p>
                </details>
              )}
            </li>
          ))}
        </ul>
      )}
      <div className="admin-pager">
        {page > 1 && <Link className="btn outline" href={link(rating, page - 1)}>{t("Plus récents", "الأحدث")}</Link>}
        {data && page * LIMIT < data.total && (
          <Link className="btn outline" href={link(rating, page + 1)}>{t("Plus anciens", "الأقدم")}</Link>
        )}
        {data && data.total > 0 && <span>{t(`${number(data.total)} avis`, `${number(data.total)} تقييمات`)}</span>}
      </div>
    </>
  )
}
