import { backend } from "@/lib/backend"

export async function GET() {
  return backend("/v1/conversations")
}
