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
  "trace_article_history",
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
          title: [
            // Drop the gazette's footnote marker: "… code du travail (1)."
            string(item.title).replace(/\s*\(\d\)\.?\s*$/, "") || id,
            string(item.article_number) && "art. " + item.article_number,
          ]
            .filter(Boolean)
            .join(" – "),
          // Shown as plain text: drop the corpus's Markdown heading and bold marks.
          excerpt: string(item.text).replace(/^#{1,6}\s+|\*\*/gm, ""),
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

/** The sources the answer cites, or all of them when it cites none by id. */
export function citedSources(message: ChatMessage): ChatSource[] {
  const all = messageSources(message)
  const text = message.text.replace(/[‐-‒]/g, "-")
  const cited = all.filter((s) => text.includes(s.id))
  return cited.length ? cited : all
}

/** The library page of a JORT passage: "journal-officiel/fr/1994/015.md" → its issue. */
export function gazettePath(location?: string, pages?: string) {
  const match = location?.match(
    /^journal-officiel\/(fr|ar)\/(\d{4})\/([\w-]+)\.md$/
  )
  if (!match) return undefined
  const page = pages?.match(/^\d+/)?.[0]
  return `bibliotheque/jort-${match[1]}-${match[2]}-${match[3]}${page ? `?page=${page}` : ""}`
}
