import type { ToolActivity } from "./chat-stream"

type Pair = readonly [fr: string, ar: string]

const titles: Record<string, Pair> = {
  search_legal_documents: ["Recherche dans les textes", "بحث في النصوص"],
  lookup_legal_reference: ["Recherche par référence", "بحث بالمرجع"],
  read_legal_document: ["Lecture du texte", "قراءة النص"],
  trace_article_history: ["Historique de l’article", "تاريخ الفصل"],
  prepare_letter: ["Rédaction de la lettre", "تحرير الرسالة"],
  web_search: ["Recherche sur le web", "بحث على الويب"],
  search_official_sources: ["Sources officielles", "المصادر الرسمية"],
  fetch_web_page: ["Lecture d’une page web", "قراءة صفحة ويب"],
}

export function toolTitle(name: string): Pair {
  return titles[name] ?? [name, name]
}

function count(value: unknown) {
  return Array.isArray(value) ? value.length : 0
}

/** One line describing what a finished tool call found, or null while it runs. */
export function toolSummary(tool: ToolActivity): Pair | null {
  if (tool.state === "running") return null
  if (tool.state === "error") return ["Échec de l’outil", "تعذّر تنفيذ الأداة"]
  const out = tool.output
  if (typeof out !== "object" || out === null) return null
  const o = out as Record<string, unknown>
  if (o.status === "error")
    return typeof o.reason === "string" && tool.name === "fetch_web_page"
      ? [o.reason, o.reason]
      : ["Service indisponible", "الخدمة غير متاحة"]
  if (o.status === "no_matches" || o.status === "no_evidence_within_budget")
    return ["Aucun résultat", "لا توجد نتائج"]
  if (Array.isArray(o.timeline)) {
    const n = o.timeline.length
    return [
      `${n} texte${n > 1 ? "s" : ""} trouvé${n > 1 ? "s" : ""}`,
      `${n} نص`,
    ]
  }
  if (o.status === "draft") return ["Brouillon prêt", "المسودة جاهزة"]
  if ("evidence" in o) {
    const n = count(o.evidence)
    return [
      `${n} passage${n > 1 ? "s" : ""} trouvé${n > 1 ? "s" : ""}`,
      `${n} مقطع`,
    ]
  }
  if ("results" in o) {
    const n = count(o.results)
    return [`${n} résultat${n > 1 ? "s" : ""}`, `${n} نتيجة`]
  }
  if (tool.name === "fetch_web_page" && typeof o.title === "string" && o.title)
    return [o.title, o.title]
  return null
}
