import { redirect } from "next/navigation"
import { route, type PageParams } from "@/lib/language"
export default async function Page({ params }: PageParams) {
  redirect(route((await params).lang, "sign-in"))
}
