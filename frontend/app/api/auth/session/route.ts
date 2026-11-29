import { sessionUser } from "@/lib/session"

export async function GET() {
  const user = await sessionUser()
  return Response.json({ user }, {
    status: user ? 200 : 401,
    headers: { "Cache-Control": "private, no-store" },
  })
}
