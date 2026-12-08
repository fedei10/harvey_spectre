import { z } from "zod"
import { backend, isConversationId } from "@/lib/backend"

const feedbackSchema = z.object({
  conversation_id: z.string().refine(isConversationId),
  message_id: z.string().min(1).max(200),
  rating: z.union([z.literal(1), z.literal(-1)]),
  comment: z.string().max(2000).optional(),
  question: z.string().max(8000).optional(),
  answer: z.string().max(40000).optional(),
})

export async function POST(req: Request) {
  const parsed = feedbackSchema.safeParse(await req.json().catch(() => null))
  if (!parsed.success) return new Response("Invalid feedback.", { status: 400 })
  return backend("/v1/feedback", {
    method: "POST",
    body: JSON.stringify(parsed.data),
  })
}
