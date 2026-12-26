import assert from 'node:assert/strict'
import { test } from 'node:test'
import { toolSummary, toolTitle } from '../lib/chat-tools.ts'
import { citedSources, gazettePath, messageSources } from '../lib/chat-sources.ts'
import { chatErrorText } from '../lib/chat-errors.ts'

const evidence = { citation_id: 'c1', title: 'Loi 99-71', text: 'Article 1', law_number: '99-71' }
const tool = (name, output, state = 'complete') => ({ id: name, name, input: {}, state, output })

test('summaries describe what each tool found', () => {
  assert.equal(toolSummary(tool('read_legal_document', null, 'running')), null)
  assert.deepEqual(toolSummary(tool('lookup_legal_reference', { status: 'ok', evidence: [evidence, evidence] }))[0], '2 passages trouvés')
  assert.deepEqual(toolSummary(tool('search_official_sources', { status: 'ok', results: [{}] }))[0], '1 résultat')
  assert.deepEqual(toolSummary(tool('web_search', { status: 'no_matches', results: [] }))[0], 'Aucun résultat')
  assert.deepEqual(toolSummary(tool('fetch_web_page', { status: 'error', reason: 'Only public internet addresses can be read.' }))[0], 'Only public internet addresses can be read.')
  assert.deepEqual(toolSummary(tool('fetch_web_page', { status: 'ok', title: 'JORT' }))[0], 'JORT')
  assert.deepEqual(toolTitle('unknown_tool'), ['unknown_tool', 'unknown_tool'])
})

test('new legal and official-web tools produce citations', () => {
  const sources = messageSources({
    id: 'm', role: 'assistant', text: '',
    tools: [
      tool('read_legal_document', { status: 'ok', evidence: [evidence] }),
      tool('search_official_sources', { status: 'ok', results: [{ title: 'JORT', url: 'https://www.iort.gov.tn/x' }] }),
      tool('fetch_web_page', { status: 'ok', title: 'ignored', content: '' }),
    ],
  })
  assert.deepEqual(sources.map(s => s.id), ['c1', 'https://www.iort.gov.tn/x'])
})

test('an answer lists only the passages it cites, with their article', () => {
  const output = { status: 'ok', evidence: [
    { ...evidence, title: 'Loi 94-29 (1).', article_number: '14 bis' },
    { ...evidence, citation_id: 'c2' },
  ] }
  const message = { id: 'm', role: 'assistant', text: 'Un mois `c1`.', tools: [tool('search_legal_documents', output)] }
  assert.deepEqual(citedSources(message).map(s => s.title), ['Loi 94-29 – art. 14 bis'])
  assert.equal(citedSources({ ...message, text: 'Un mois.' }).length, 2)
})

test('users never see raw backend errors', () => {
  assert.match(chatErrorText('The model took too long to respond. Please retry.')[0], /trop de temps/)
  assert.match(chatErrorText('Groq rejected the configured API key.')[0], /Une erreur est survenue/)
})

test('a JORT passage links to its page in the library', () => {
  assert.equal(gazettePath('journal-officiel/fr/1994/015.md', '14–15'), 'bibliotheque/jort-fr-1994-015?page=14')
  assert.equal(gazettePath('https://legislation.tn/x'), undefined)
})
