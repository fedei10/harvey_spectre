import { AccountScreen } from "@/components/account-screen"
import type { PageParams, Language } from "@/lib/language"
export default async function Page({
  params,
  searchParams,
}: PageParams & {
  searchParams: Promise<{ redirect_url?: string | string[] }>
}) {
  return (
    <AccountScreen
      lang={(await params).lang as Language}
      returnTo={(await searchParams).redirect_url}
      signup
    />
  )
}
