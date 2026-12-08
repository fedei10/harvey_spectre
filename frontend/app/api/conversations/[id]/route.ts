import { z } from "zod"
import { backend, isConversationId } from "@/lib/backend"

type Context = { params: Promise<{ id: string }> }

export async function GET(_: Request, { params }: Context) {
  const { id } = await params
  if (!isConversationId(id))
    return new Response("Invalid conversation.", { status: 400 })
  return backend(`/v1/conversations/${id}`)
}

const renameSchema = z.object({ title: z.string().trim().min(1).max(200) })

export async function PATCH(req: Request, { params }: Context) {
  const { id } = await params
  if (!isConversationId(id))
    return new Response("Invalid conversation.", { status: 400 })
  const parsed = renameSchema.safeParse(await req.json().catch(() => null))
  if (!parsed.success) return new Response("Invalid title.", { status: 400 })
  return backend(`/v1/conversations/${id}`, {
    method: "PATCH",
    body: JSON.stringify(parsed.data),
  })
}

export async function DELETE(_: Request, { params }: Context) {
  const { id } = await params
  if (!isConversationId(id))
    return new Response("Invalid conversation.", { status: 400 })
  return backend(`/v1/conversations/${id}`, { method: "DELETE" })
}
