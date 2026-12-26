/** Load once per key and keep the result for `ttl` ms. Failures and nulls are
 * not kept. A load that stalls for `stall` ms is raced by a second one. */
export function remember<T>(ttl: number, stall: number) {
  const entries = new Map<string, { value: Promise<T | null>; expires: number }>()
  return (key: string, load: () => Promise<T | null>) => {
    const now = Date.now()
    for (const [k, entry] of entries) if (entry.expires <= now) entries.delete(k)
    const known = entries.get(key)
    if (known) return known.value
    const value = hedged(load, stall)
    const entry = { value, expires: now + ttl }
    entries.set(key, entry)
    const forget = () => {
      if (entries.get(key) === entry) entries.delete(key)
    }
    value.then((result) => result === null && forget(), forget)
    return value
  }
}

function hedged<T>(load: () => Promise<T>, stall: number) {
  return new Promise<T>((resolve, reject) => {
    let failures = 0
    const attempt = () =>
      load().then(resolve, (error) => {
        if (++failures === 2) reject(error)
      })
    const timer = setTimeout(attempt, stall)
    // Still pending after `stall`, or failed early: the second load decides.
    load().then(
      (result) => {
        clearTimeout(timer)
        resolve(result)
      },
      (error) => {
        if (++failures === 2) reject(error)
      }
    )
  })
}
