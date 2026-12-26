/** Pure helpers of the admin area, kept free of imports so node can test them. */
export const DAYS = [7, 30, 90]
export const periodOf = (value: unknown) =>
  DAYS.find((days) => String(days) === value) ?? 30

export const isRequestId = (value: string) =>
  /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value)

export function duration(ms: number | null | undefined, lang: string) {
  if (ms == null) return "—"
  const locale = lang === "ar" ? "ar-TN" : "fr-FR"
  const format = (value: number, unit: string, digits: number) =>
    new Intl.NumberFormat(locale, {
      style: "unit",
      unit,
      unitDisplay: "short",
      maximumFractionDigits: digits,
    }).format(value)
  return ms < 1000
    ? format(Math.round(ms), "millisecond", 0)
    : format(ms / 1000, "second", ms < 10_000 ? 1 : 0)
}

/** Smallest "round" axis top that holds every value. */
export function axisTop(values: number[]) {
  const max = Math.max(0, ...values)
  if (max <= 4) return 4
  const power = 10 ** Math.floor(Math.log10(max))
  return [1, 2, 4, 6, 8, 10].map((n) => n * power).find((n) => n >= max)!
}

/** Spreadsheets run cells that start with = + - @, and this text comes from users. */
export function csv(rows: Record<string, unknown>[], columns: string[]) {
  const cell = (value: unknown) => {
    const text = value == null ? "" : String(value)
    const safe =
      typeof value !== "number" && /^[=+\-@\t\r]/.test(text) ? `'${text}` : text
    return `"${safe.replaceAll('"', '""')}"`
  }
  return (
    "\uFEFF" +
    [columns, ...rows.map((row) => columns.map((name) => row[name]))]
      .map((row) => row.map(cell).join(","))
      .join("\r\n")
  )
}
