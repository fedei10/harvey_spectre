import assert from "node:assert/strict"
import { test } from "node:test"
import { linkCitations } from "../lib/chat-citations.ts"

const A = "journal-officiel/fr/1964/063:L584:article:L598:1"
const B = "journal-officiel/fr/1964/063:L584:article:L598:12"
const numbers = new Map([
  [A, 1],
  [B, 2],
  ["https://legislation.tn/x", 3],
])
const chip = (n) => `<citation n="${n}"></citation>`

test("links known ids and strips the wrapping the model adds", () => {
  assert.equal(
    linkCitations(`Le virement est autorisé [${A}].`, numbers),
    `Le virement est autorisé ${chip(1)}.`
  )
  assert.equal(
    linkCitations(`Texte (citation_id: \`${B}\`)`, numbers),
    `Texte ${chip(2)}`
  )
  assert.equal(linkCitations(`fin \`\`${A}\`\``, numbers), `fin ${chip(1)}`)
  assert.equal(linkCitations(`| citation_id \`${A}\` |`, numbers), `| ${chip(1)} |`)
  assert.equal(linkCitations(`p. 14. \`citation_id: ${A}\``, numbers), `p. 14. ${chip(1)}`)
  assert.equal(
    linkCitations(`Voir [${A}, ${B}]`, numbers),
    `Voir ${chip(1)}${chip(2)}`
  )
})

test("links ids written with typographic hyphens inside 【】 (gpt-oss)", () => {
  const typographic = A.replace("-", "‑")
  assert.equal(
    linkCitations(`Art. premier【${typographic}】`, numbers),
    `Art. premier${chip(1)}`
  )
})

test("a longer id is never split by a shorter one", () => {
  assert.equal(linkCitations(B, numbers), chip(2))
})

test("unknown ids, URLs and plain brackets stay as written", () => {
  const text =
    "Selon [journal-officiel/fr/2030/001:L1:article:L2:1] et [la loi](https://legislation.tn/x) [note]"
  assert.equal(linkCitations(text, numbers), text)
  assert.equal(linkCitations("Rien à citer.", new Map()), "Rien à citer.")
})

test("a markdown link around an id keeps its label and the chip only", () => {
  assert.equal(
    linkCitations(`Voir [art. 5 \`${A}\`](https://example.com/x).`, numbers),
    `Voir art. 5 ${chip(1)}.`
  )
  assert.equal(linkCitations(`[${A}](${A})`, numbers).includes("["), false)
})
