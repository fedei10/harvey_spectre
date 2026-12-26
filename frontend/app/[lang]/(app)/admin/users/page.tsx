import Link from "next/link"
import { clerkClient } from "@clerk/nextjs/server"
import { Search as SearchIcon } from "lucide-react"
import { Head, Unavailable } from "@/components/admin/parts"
import { adminData, formats, requireAdmin, type Search } from "@/lib/admin"
import { route, type PageParams } from "@/lib/language"
import { PROFILES } from "@/lib/profile"

type Activity = { user_id: string; conversations: number; last_seen: string }
const LIMIT = 50

export default async function AdminUsers({ params, searchParams }: PageParams & Search) {
  const { lang } = await params
  await requireAdmin(lang)
  const query = await searchParams
  const { t, number, when, day } = formats(lang)
  const path = route(lang, "admin/users")
  const q = typeof query.q === "string" ? query.q.trim().slice(0, 100) : ""
  const page = Math.min(500, Math.max(1, Math.trunc(Number(query.page)) || 1))
  const link = (p: number) => `${path}?${new URLSearchParams({ q, page: String(p) })}`
  const list = await (await clerkClient()).users
    .getUserList({ limit: LIMIT, offset: (page - 1) * LIMIT, orderBy: "-created_at", ...(q && { query: q }) })
    .catch(() => null)
  const ids = list?.data.map((user) => `user=${encodeURIComponent(user.id)}`).join("&")
  const activity = ids ? await adminData<{ items: Activity[] }>(`activity?${ids}`) : null
  const seen = new Map(activity?.items.map((row) => [row.user_id, row]))
  return (
    <>
      <Head title={t("Utilisateurs", "المستخدمون")}>
        <form className="admin-search" action={path} role="search">
          <input
            name="q"
            defaultValue={q}
            aria-label={t("Nom ou adresse e-mail", "الاسم أو البريد الإلكتروني")}
            placeholder={t("Nom ou adresse e-mail", "الاسم أو البريد الإلكتروني")}
          />
          <button className="icon-button" aria-label={t("Rechercher", "بحث")}>
            <SearchIcon size={16} aria-hidden="true" />
          </button>
        </form>
      </Head>
      {!list ? (
        <Unavailable lang={lang} what={t("Les comptes sont indisponibles.", "الحسابات غير متاحة.")} />
      ) : list.data.length === 0 ? (
        <div className="admin-empty">
          <p>{t("Aucun compte ne correspond.", "لا يوجد حساب مطابق.")}</p>
        </div>
      ) : (
        <div className="admin-panel admin-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">{t("Compte", "الحساب")}</th>
                <th scope="col">{t("Rôle", "الدور")}</th>
                <th scope="col">{t("Profil", "الصفة")}</th>
                <th scope="col" className="num">{t("Discussions", "المحادثات")}</th>
                <th scope="col">{t("Dernière activité", "آخر نشاط")}</th>
                <th scope="col">{t("Inscription", "التسجيل")}</th>
              </tr>
            </thead>
            <tbody>
              {list.data.map((user) => {
                const row = seen.get(user.id)
                const profile = PROFILES.find(([value]) => value === user.publicMetadata.profile)
                const email = user.primaryEmailAddress?.emailAddress
                return (
                  <tr key={user.id}>
                    <th scope="row">
                      <bdi>{user.fullName || user.username || email || "—"}</bdi>
                      {email && (user.fullName || user.username) && <bdi className="admin-soft">{email}</bdi>}
                    </th>
                    <td>{user.publicMetadata.role === "admin" ? t("Administrateur", "مدير") : t("Utilisateur", "مستخدم")}</td>
                    <td>{profile ? t(profile[1], profile[2]) : "—"}</td>
                    <td className="num">{activity ? number(row?.conversations ?? 0) : "—"}</td>
                    <td className="nowrap">{row ? when(row.last_seen) : "—"}</td>
                    <td className="nowrap">{day(user.createdAt)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      <div className="admin-pager">
        {page > 1 && <Link className="btn outline" href={link(page - 1)}>{t("Page précédente", "الصفحة السابقة")}</Link>}
        {list && page * LIMIT < list.totalCount && (
          <Link className="btn outline" href={link(page + 1)}>{t("Page suivante", "الصفحة التالية")}</Link>
        )}
        {list && <span>{t(`${number(list.totalCount)} comptes`, `${number(list.totalCount)} حسابات`)}</span>}
      </div>
    </>
  )
}
