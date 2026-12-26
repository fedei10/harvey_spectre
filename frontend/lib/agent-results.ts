// Typed views of what the agent's own steps return. Anything malformed is null,
// so an old or partial conversation falls back to the plain tool row.
type Pair = readonly [fr: string, ar: string]

export type HistoryEvent = {
  year: number
  jort: string
  kind: string
  title: string
  id: string
}
export type History = { code: string; article: string; events: HistoryEvent[] }
export type Check = {
  checked: number
  supported: number
  flagged: { claim: string; verdict: string; reason: string }[]
}
export type Letter = { title: string; body: string }

function record(value: unknown): Record<string, unknown> | null {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null
}
const rows = (value: unknown) =>
  (Array.isArray(value) ? value : [])
    .map(record)
    .filter((v): v is Record<string, unknown> => v !== null)
const text = (value: unknown) => (typeof value === "string" ? value : "")

export function readPlan(output: unknown): string[] {
  const questions = record(output)?.questions
  return Array.isArray(questions)
    ? questions.filter((q): q is string => typeof q === "string")
    : []
}

export function readHistory(output: unknown): History | null {
  const o = record(output)
  const events = rows(o?.timeline).flatMap((e) =>
    typeof e.year === "number" && text(e.citation_id)
      ? {
          year: e.year,
          jort: text(e.jort_number),
          kind: text(e.kind),
          title: text(e.title).replace(/\s*\(\d\)\.?\s*$/, ""),
          id: text(e.citation_id),
        }
      : []
  )
  return o && events.length
    ? { code: text(o.code), article: text(o.article), events }
    : null
}

export function readCheck(output: unknown): Check | null {
  const o = record(output)
  if (o?.status !== "ok" || typeof o.checked !== "number" || !o.checked)
    return null
  return {
    checked: o.checked,
    supported: Number(o.supported) || 0,
    flagged: rows(o.flagged).map((f) => ({
      claim: text(f.claim).replace(/\*\*|`/g, ""),
      verdict: text(f.verdict),
      reason: text(f.reason),
    })),
  }
}

export function readLetter(output: unknown): Letter | null {
  const o = record(output)
  return o?.status === "draft" && text(o.body)
    ? { title: text(o.title), body: text(o.body) }
    : null
}

const kinds: Record<string, Pair> = {
  original: ["Texte d’origine", "النص الأصلي"],
  added: ["Ajouté", "أُضيف"],
  amended: ["Modifié", "نُقّح"],
  replaced: ["Remplacé", "عُوّض"],
  repealed: ["Abrogé", "أُلغي"],
  suspended: ["Suspendu", "عُلّق"],
}
export const kindLabel = (kind: string): Pair =>
  kinds[kind] ?? ["Mentionné", "ذُكر"]

const documentErrors: Record<string, Pair> = {
  too_large: [
    "Fichier trop lourd (5 Mo maximum).",
    "الملف كبير جداً (5 ميغابايت كحد أقصى).",
  ],
  unsupported: [
    "Format non lisible. Utilisez un PDF, un DOCX ou un fichier texte.",
    "صيغة غير مقروءة. استعمل ملف PDF أو DOCX أو ملفاً نصياً.",
  ],
  no_text: [
    "Aucun texte trouvé : ce document est peut-être un scan.",
    "لم يُعثر على نص: قد تكون الوثيقة صورة ممسوحة.",
  ],
}
export const documentError = (code: string): Pair =>
  documentErrors[code] ?? [
    "Le document n’a pas pu être lu.",
    "تعذّرت قراءة الوثيقة.",
  ]

/** A page Word and LibreOffice open as a document. */
export function letterHtml({ title, body }: Letter) {
  const escape = (s: string) =>
    s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
  const dir = /[\u0600-\u06ff]/.test(body) ? "rtl" : "ltr"
  return `<!DOCTYPE html><html dir="${dir}"><head><meta charset="utf-8"><title>${escape(title)}</title></head><body style="font-family:serif;font-size:12pt">${escape(
    body
  )
    .split("\n")
    .map((line) => `<p style="margin:0">${line || "&nbsp;"}</p>`)
    .join("")}</body></html>`
}
