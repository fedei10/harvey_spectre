import { SiteFooter } from "@/components/site-footer"
import type { PageParams } from "@/lib/language"

export default async function MarketingLayout({
  children,
  params,
}: PageParams & { children: React.ReactNode }) {
  return (
    <>
      {children}
      <SiteFooter lang={(await params).lang} />
    </>
  )
}
