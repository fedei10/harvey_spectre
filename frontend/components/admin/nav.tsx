"use client"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { UserButton } from "@clerk/nextjs"
import {
  Activity,
  ArrowLeft,
  ChartColumn,
  FileQuestion,
  Languages,
  ScrollText,
  ThumbsUp,
  Users,
} from "lucide-react"
import { Wordmark } from "@/components/brand"
import { ThemeToggle } from "@/components/theme-toggle"
import { route } from "@/lib/language"
import { useLanguage } from "@/lib/use-language"

export function AdminNav() {
  const { lang, t } = useLanguage()
  const path = usePathname()
  const other = lang === "ar" ? "fr" : "ar"
  const items = [
    ["admin", t("Vue d’ensemble", "نظرة عامة"), ChartColumn],
    ["admin/logs", t("Journaux", "السجلات"), ScrollText],
    ["admin/feedback", t("Avis", "التقييمات"), ThumbsUp],
    ["admin/gaps", t("Lacunes", "الثغرات"), FileQuestion],
    ["admin/users", t("Utilisateurs", "المستخدمون"), Users],
    ["admin/system", t("Système", "النظام"), Activity],
  ] as const
  return (
    <aside className="admin-side">
      <Link href={route(lang)} className="brand-home" aria-label={t("Accueil 9anounji", "الصفحة الرئيسية")}>
        <Wordmark />
      </Link>
      <nav aria-label={t("Administration", "الإدارة")}>
        {items.map(([to, label, Icon]) => {
          const href = route(lang, to)
          const active = to === "admin" ? path === href : path.startsWith(href)
          return (
            <Link key={to} href={href} className="sidebar-action" aria-current={active ? "page" : undefined}>
              <Icon size={16} aria-hidden="true" />
              {label}
            </Link>
          )
        })}
      </nav>
      <Link className="sidebar-action admin-back" href={route(lang, "chat")}>
        <ArrowLeft size={16} aria-hidden="true" />
        <span>{t("Retour à l’assistant", "العودة إلى المساعد")}</span>
      </Link>
      <div className="sidebar-foot">
        <UserButton />
        <ThemeToggle label={t("Changer de thème", "تغيير المظهر")} />
        <Link
          className="icon-button"
          href={route(other, path.split("/").slice(2).join("/"))}
          lang={other}
          aria-label={t("العربية", "Français")}
          title={t("العربية", "Français")}
        >
          <Languages size={16} aria-hidden="true" />
        </Link>
      </div>
    </aside>
  )
}
