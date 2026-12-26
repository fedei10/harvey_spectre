import { choose, type Language } from "./language"

export type LibraryItem = {
  id: number
  key: string
  kind: "page" | "codes" | "lois" | "decrets"
  page: number
  ref: string | null
  title: string
  doc_title: string
  lang: Language
  year: number | null
  source: string
  has_pdf: boolean
  excerpt: string
}
export type LibraryResults = {
  total: number
  page: number
  page_size: number
  items: LibraryItem[]
}
export type LibraryDocument = {
  key: string
  source: string
  lang: Language
  year: number | null
  title: string
  url: string | null
  has_pdf: boolean
  pages: number
  laws: { kind: string; page: number; ref: string | null; title: string }[]
}

/** Public FastAPI library data for server components; null when unavailable. */
export async function library<T>(path: string): Promise<T | null | "missing"> {
  const base = (process.env.LIBRARY_URL ?? "http://127.0.0.1:8010").replace(
    /\/$/,
    ""
  )
  try {
    const response = await fetch(`${base}/v1/library/${path}`, {
      cache: "no-store",
    })
    if (response.status === 404 || response.status === 422) return "missing"
    return response.ok ? ((await response.json()) as T) : null
  } catch {
    return null
  }
}

export function collections(lang: Language) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return [
    {
      id: "jort",
      tag: t("Publications", "منشورات"),
      title: t("Journal officiel", "الرائد الرسمي"),
      description: t(
        "Numéros du JORT en français et en arabe",
        "أعداد الرائد الرسمي بالعربية والفرنسية"
      ),
      tone: "sage",
    },
    {
      id: "codes",
      tag: t("Textes législatifs", "نصوص تشريعية"),
      title: t("Codes tunisiens", "المجلات التونسية"),
      description: t(
        "Codes et lois qui les promulguent",
        "المجلات والقوانين المتعلقة بإصدارها"
      ),
      tone: "blue",
    },
    {
      id: "lois",
      tag: t("Textes législatifs", "نصوص تشريعية"),
      title: t("Lois", "القوانين"),
      description: t(
        "Lois, lois organiques et décrets-lois",
        "القوانين والقوانين الأساسية والمراسيم"
      ),
      tone: "sage",
    },
    {
      id: "decrets",
      tag: t("Textes réglementaires", "نصوص ترتيبية"),
      title: t("Décrets et arrêtés", "الأوامر والقرارات"),
      description: t(
        "Retrouvez les références de publication",
        "اطّلع على مراجع النشر"
      ),
      tone: "apricot",
    },
    {
      id: "notes",
      tag: t("Administrations", "الإدارات"),
      title: t("Circulaires et notes", "المناشير والمذكرات"),
      description: t(
        "Fiscalité, douane, banque, assurance et marchés financiers",
        "الجباية والديوانة والبنوك والتأمين والأسواق المالية"
      ),
      tone: "blue",
    },
  ]
}
