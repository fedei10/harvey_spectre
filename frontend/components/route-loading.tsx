"use client"
import { Spinner } from "@/components/ui/spinner"
import { useLanguage } from "@/lib/use-language"

export function RouteLoading() {
  const { t } = useLanguage()
  return (
    <main id="main-content" className="content-wrap section grid place-items-center">
      <Spinner
        className="size-6 text-muted-foreground"
        aria-label={t("Chargement…", "جارٍ التحميل…")}
      />
    </main>
  )
}
