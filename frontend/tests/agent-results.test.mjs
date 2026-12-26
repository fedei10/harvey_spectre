import assert from 'node:assert/strict'
import { test } from 'node:test'
import { documentError, kindLabel, letterHtml, readCheck, readHistory, readLetter, readPlan } from '../lib/agent-results.ts'

test('agent results are read, and malformed ones are ignored', () => {
  const history = readHistory({ code: 'code de commerce', article: '410', timeline: [
    { year: 1996, jort_number: '029', kind: 'replaced', title: 'Loi n° 96-28 (1).', citation_id: 'a' }, { year: 'x' }, null] })
  assert.deepEqual(history.events, [{ year: 1996, jort: '029', kind: 'replaced', title: 'Loi n° 96-28', id: 'a' }])
  assert.equal(readCheck({ status: 'ok', checked: 2, supported: 1, flagged: [{ claim: 'x', verdict: 'partial' }] }).flagged[0].reason, '')
  assert.deepEqual(readPlan({ questions: ['a', 1] }), ['a'])
  for (const bad of [null, 'text', [], {}, { status: 'unavailable', checked: 0 }]) {
    assert.equal(readHistory(bad), null)
    assert.equal(readCheck(bad), null)
    assert.equal(readLetter(bad), null)
    assert.deepEqual(readPlan(bad), [])
  }
  assert.equal(kindLabel('?')[0], 'Mentionné')
  assert.match(documentError('?')[0], /pas pu être lu/)
})

test('a letter is escaped and keeps its direction', () => {
  const html = letterHtml({ title: '<b>', body: 'A & <script>\n\nB' })
  assert.ok(!html.includes('<script>') && html.includes('A &amp; &lt;script&gt;') && html.includes('dir="ltr"'))
  assert.ok(letterHtml({ title: '', body: 'السيد' }).includes('dir="rtl"'))
})
