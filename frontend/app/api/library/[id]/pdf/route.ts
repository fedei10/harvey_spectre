/** Stream a library PDF from FastAPI. Public, like the library itself. */
export async function GET(
  request: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params
  if (!/^(jort|doc)-[\w-]{1,80}$/.test(id))
    return new Response("Not found.", { status: 404 })
  const base = (process.env.LIBRARY_URL ?? "http://127.0.0.1:8010").replace(
    /\/$/,
    ""
  )
  const range = request.headers.get("range")
  try {
    const response = await fetch(`${base}/v1/library/documents/${id}/pdf`, {
      headers: range ? { Range: range } : {},
      signal: request.signal,
      cache: "no-store",
    })
    if (!response.ok) return new Response("Not found.", { status: response.status })
    const headers = new Headers({ "Cache-Control": "public, max-age=3600" })
    for (const name of [
      "content-type",
      "content-length",
      "content-range",
      "accept-ranges",
      "content-disposition",
      "etag",
      "last-modified",
    ]) {
      const value = response.headers.get(name)
      if (value) headers.set(name, value)
    }
    return new Response(response.body, { status: response.status, headers })
  } catch {
    return new Response("The library is unavailable.", { status: 502 })
  }
}
