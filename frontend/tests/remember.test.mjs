import assert from "node:assert/strict"
import { test } from "node:test"
import { remember } from "../lib/remember.ts"

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

test("loads once per key, then again after it expires", async () => {
  const get = remember(40, 1000)
  let calls = 0
  const load = async () => ++calls
  assert.deepEqual(await Promise.all([get("a", load), get("a", load)]), [1, 1])
  assert.equal(await get("b", load), 2)
  await wait(50)
  assert.equal(await get("a", load), 3)
})
test("keeps neither failures nor missing users", async () => {
  const get = remember(1000, 5)
  await assert.rejects(get("a", async () => { throw new Error("down") }), /down/)
  assert.equal(await get("a", async () => null), null)
  assert.equal(await get("a", async () => "ok"), "ok")
})
test("a stalled load is raced by a second one", async () => {
  const get = remember(1000, 10)
  let calls = 0
  const load = () => (++calls === 1 ? new Promise(() => {}) : Promise.resolve("second"))
  assert.equal(await get("a", load), "second")
  assert.equal(calls, 2)
})
