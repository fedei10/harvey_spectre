import assert from "node:assert/strict"
import test from "node:test"
import { axisTop, csv, isRequestId, periodOf } from "../lib/admin-format.ts"

test("csv quotes text and disarms spreadsheet formulas", () => {
  const out = csv([{ q: '=HYPERLINK("x")', n: -1 }, { q: "a,\nb", n: null }], ["q", "n"])
  assert.equal(out, '\uFEFF"q","n"\r\n"\'=HYPERLINK(""x"")","-1"\r\n"a,\nb",""')
})

test("axis, period and request id accept only sound values", () => {
  assert.deepEqual([[], [3], [9], [10], [11], [87], [420]].map(axisTop), [4, 4, 10, 10, 20, 100, 600])
  assert.deepEqual(["7", "8", undefined].map(periodOf), [7, 30, 30])
  assert.equal(isRequestId("609a4e1b-c8ab-4815-941a-871fe6446df2"), true)
  assert.equal(isRequestId('x"} or {job="y'), false)
})
