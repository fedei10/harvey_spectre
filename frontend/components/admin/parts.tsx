import Link from "next/link"
import { CircleAlert, CircleCheck, TriangleAlert } from "lucide-react"
import { choose } from "@/lib/language"
import { DAYS, axisTop } from "@/lib/admin-format"

export function Head({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <header className="admin-head">
      <h1>{title}</h1>
      {children}
    </header>
  )
}

/** Links that look like a segmented control: the choice lives in the URL. */
export function Tabs({ label, items }: { label: string; items: { href: string; text: string; active: boolean }[] }) {
  return (
    <nav className="admin-tabs" aria-label={label}>
      {items.map((item) => (
        <Link key={item.href} href={item.href} aria-current={item.active ? "true" : undefined} scroll={false}>
          {item.text}
        </Link>
      ))}
    </nav>
  )
}

export function Period({ lang, path, days }: { lang: string; path: string; days: number }) {
  return (
    <Tabs
      label={choose(lang, "Période", "الفترة")}
      items={DAYS.map((d) => ({
        href: `${path}?days=${d}`,
        text: choose(lang, `${d} jours`, d === 7 ? "7 أيام" : `${d} يومًا`),
        active: d === days,
      }))}
    />
  )
}

export function State({ kind, children }: { kind: "ok" | "warning" | "error"; children: React.ReactNode }) {
  const Icon = { ok: CircleCheck, warning: TriangleAlert, error: CircleAlert }[kind]
  return (
    <span className="admin-state" data-kind={kind}>
      <Icon size={15} aria-hidden="true" />
      {children}
    </span>
  )
}

export function Unavailable({ lang, what }: { lang: string; what: string }) {
  return (
    <div className="admin-empty" role="alert">
      <State kind="error">{what}</State>
      <p>
        {choose(
          lang,
          "Consultez la page Système pour voir quel service ne répond pas, puis rechargez cette page.",
          "راجع صفحة النظام لمعرفة الخدمة المتوقفة، ثم أعد تحميل الصفحة."
        )}
      </p>
    </div>
  )
}

/** One series, one hue. The same numbers follow in a table. */
export function DayChart({
  title,
  unit,
  lang,
  points,
}: {
  title: string
  unit: string
  lang: string
  points: { label: string; tick: string; value: number }[]
}) {
  const top = axisTop(points.map((p) => p.value))
  const every = Math.ceil(points.length / 6)
  return (
    <section className="admin-panel">
      <h2>{title}</h2>
      <div className="day-chart" aria-hidden="true">
        <div className="day-axis">
          {[top, top / 2, 0].map((n) => (
            <span key={n}>{n}</span>
          ))}
        </div>
        <div className="day-plot">
          {points.map((p) => (
            <span key={p.label} className="day-slot">
              <i style={{ height: `${(p.value / top) * 100}%` }} />
              <b>
                {p.label}
                <strong>
                  {unit} : {p.value}
                </strong>
              </b>
            </span>
          ))}
        </div>
        <div className="day-labels">
          {points.map((p, i) => (
            <span key={p.label}>{(points.length - 1 - i) % every === 0 && <em>{p.tick}</em>}</span>
          ))}
        </div>
      </div>
      <details className="admin-details">
        <summary>{choose(lang, "Voir les chiffres", "عرض الأرقام")}</summary>
        <div className="admin-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">{choose(lang, "Jour", "اليوم")}</th>
                <th scope="col" className="num">{title}</th>
              </tr>
            </thead>
            <tbody>
              {points.toReversed().map((p) => (
                <tr key={p.label}>
                  <td>{p.label}</td>
                  <td className="num">{p.value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  )
}
