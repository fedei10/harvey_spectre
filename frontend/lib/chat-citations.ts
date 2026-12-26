/** Tag Streamdown renders as a numbered citation chip. */
export const CITATION_TAG = "citation"

const escape = (value: string) => value.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&")

/**
 * Replace each known citation id in an answer with a numbered chip tag.
 * Only ids the tools returned are linked, so an invented id stays visible
 * as plain text. Wrapping the model adds ("[id]", "(citation_id: id)",
 * backticks, "[id1, id2]") collapses to the chips alone.
 */
export function linkCitations(text: string, numbers: Map<string, number>) {
  // Web sources are URLs the model already writes as markdown links.
  const ids = [...numbers.keys()].filter((id) => !/^https?:/.test(id))
  if (!ids.length) return text
  // Some models (gpt-oss) write ids with typographic hyphens (U+2010-2012).
  text = text.replace(/[‐-‒]/g, "-")
  // Longest first, so an id never matches inside a longer one.
  ids.sort((a, b) => b.length - a.length)
  const pattern = new RegExp(
    `\`*(?:citation[_ ]id\\s*[:=]?\\s*)?\`*(${ids.map(escape).join("|")})\`*`,
    "g"
  )
  const chip = (n: number) => `<${CITATION_TAG} n="${n}"></${CITATION_TAG}>`
  const linked = text.replace(pattern, (_, id: string) =>
    chip(numbers.get(id)!)
  )
  const chips = `(?:<${CITATION_TAG} n="\\d+"></${CITATION_TAG}>[\\s,;]*)+`
  // Links render as buttons, which cannot hold the chip's button: keep the label.
  const unlinked = linked.replace(
    new RegExp(`\\[([^\\[\\]\\n]*<${CITATION_TAG} n=[^\\[\\]\\n]*)\\]\\([^()\\n]*\\)`, "g"),
    "$1"
  )
  return unlinked.replace(
    new RegExp(`[\\[(【]\\s*(?:sources?\\s*:\\s*)?(${chips})[\\])】]`, "gi"),
    (_, inner: string) => inner.replace(/>[\s,;]+(?=<|$)/g, ">")
  )
}
