import type { LogEvent } from "./admin"

type Pair = readonly [string, string]
const pick = (table: Record<string, Pair>, key: string, lang: string) =>
  table[key]?.[lang === "ar" ? 1 : 0] ?? key

export const signalLabel = (key: string, lang: string) =>
  pick(
    {
      missing_law: ["Texte absent", "نص غير موجود"],
      abstained: ["Aucune source trouvée", "لم يُعثر على مصدر"],
      web_needed: ["Recherche web nécessaire", "احتاج إلى بحث على الويب"],
      downvote: ["Mal notée", "تقييم سلبي"],
      unverified: ["Non vérifiée", "غير موثّقة"],
      low_score: ["Score faible", "نتيجة ضعيفة"],
    },
    key,
    lang
  )

export const toolLabel = (key: string, lang: string) =>
  pick(
    {
      search_legal_documents: ["Recherche dans le corpus", "البحث في النصوص"],
      lookup_legal_reference: ["Recherche d’une référence", "البحث عن مرجع"],
      read_legal_document: ["Lecture d’un texte", "قراءة نص"],
      trace_article_history: ["Historique d’un article", "تاريخ فصل"],
      prepare_letter: ["Rédaction d’un courrier", "صياغة رسالة"],
      search_official_sources: ["Sources officielles", "المصادر الرسمية"],
      web_search: ["Recherche web", "البحث على الويب"],
      fetch_web_page: ["Lecture d’une page web", "قراءة صفحة ويب"],
      other: ["Autre", "أخرى"],
    },
    key,
    lang
  )

export const eventLabel = (key: string, lang: string) =>
  pick(
    {
      request: ["Requête terminée", "انتهى الطلب"],
      proxy: ["Réponse du site", "استجابة الموقع"],
      graph_start: ["Agent démarré", "بدأ الوكيل"],
      first_token: ["Premier mot affiché", "ظهور أول كلمة"],
      model_result: ["Réponse du modèle", "استجابة النموذج"],
      model_error: ["Erreur du modèle", "خطأ في النموذج"],
      tool_start: ["Outil lancé", "تشغيل أداة"],
      tool_result: ["Outil", "أداة"],
      retrieval: ["Recherche dans l’index", "البحث في الفهرس"],
      unseen_citations: ["Citations hors sources", "استشهادات خارج المصادر"],
      answer_rewrite: ["Réponse réécrite", "إعادة صياغة الإجابة"],
      stream_error: ["Réponse en erreur", "خطأ في الإجابة"],
      stream_done: ["Réponse terminée", "اكتملت الإجابة"],
      exception: ["Exception", "استثناء"],
    },
    key,
    lang
  )

/** What went wrong, or null. */
export function problem(e: LogEvent): "error" | "warning" | null {
  if (
    e.outcome === "error" ||
    e.failed ||
    (e.status ?? 0) >= 400 ||
    ["model_error", "stream_error", "exception"].includes(e.event)
  )
    return "error"
  return e.outcome === "interrupted" || e.event === "unseen_citations" ? "warning" : null
}

export function detail(e: LogEvent, lang: string) {
  const ar = lang === "ar"
  return [
    e.route,
    e.tool && toolLabel(e.tool, lang),
    e.status ? `HTTP ${e.status}` : null,
    e.error_type,
    e.attempt && e.attempt > 1 ? `${ar ? "محاولة" : "essai"} ${e.attempt}` : null,
    e.hits != null && e.hits >= 0 ? `${e.hits} ${ar ? "نتائج" : "résultats"}` : null,
    e.count != null ? `${e.count}` : null,
  ]
    .filter(Boolean)
    .join(" · ")
}
