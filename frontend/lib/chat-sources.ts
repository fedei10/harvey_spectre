import type { ChatMessage } from "./chat-stream"

export type ChatSource = {
  id: string
  title: string
  excerpt: string
  url?: string
  location?: string
  pages?: string
  reference?: string
}
// Tools whose output carries citable evidence, by output shape.
const LEGAL_TOOLS = new Set([
  "search_legal_documents",
  "lookup_legal_reference",
  "read_legal_document",
])
const WEB_TOOLS = new Set(["web_search", "search_official_sources"])

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
}
function string(value: unknown) {
  return typeof value === "string" ? value : ""
}
function webUrl(value: unknown) {
  if (typeof value !== "string") return undefined
  try {
    const url = new URL(value)
    return ["http:", "https:"].includes(url.protocol) ? url.href : undefined
  } catch {
    return undefined
  }
}
export function messageSources(message: ChatMessage): ChatSource[] {
  const found = new Map<string, ChatSource>()
  for (const tool of message.tools ?? []) {
    const out = tool.output
    if (tool.state !== "complete" || !record(out) || out.status !== "ok")
      continue
    if (LEGAL_TOOLS.has(tool.name) && Array.isArray(out.evidence)) {
      for (const item of out.evidence) {
        if (!record(item) || !string(item.citation_id)) continue
        const id = string(item.citation_id)
        const reference = [
          item.law_number,
          item.article_number,
          item.publication_year,
          item.jort_number && "JORT " + item.jort_number,
        ]
          .filter(Boolean)
          .join(" · ")
        found.set(id, {
          id,
          title: string(item.title) || id,
          excerpt: string(item.text),
          reference,
          location: string(item.source_path),
          pages: Array.isArray(item.page_range)
            ? item.page_range.filter(Number.isInteger).join("–")
            : undefined,
          url: webUrl(item.source_url) || webUrl(item.source_path),
        })
      }
    }
    if (WEB_TOOLS.has(tool.name) && Array.isArray(out.results)) {
      for (const item of out.results) {
        if (!record(item)) continue
        const url = webUrl(item.url)
        if (url)
          found.set(url, {
            id: url,
            url,
            title: string(item.title) || new URL(url).hostname,
            excerpt: string(item.content),
          })
      }
    }
  }
  return [...found.values()]
}
