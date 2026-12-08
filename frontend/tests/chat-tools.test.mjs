import assert from 'node:assert/strict'
import { test } from 'node:test'
import { toolSummary, toolTitle } from '../lib/chat-tools.ts'
import { messageSources } from '../lib/chat-sources.ts'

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
