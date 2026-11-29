"use client"

import { MoonIcon, SunIcon } from "lucide-react"
import { useTheme } from "next-themes"
import { Button } from "@/components/ui/button"

export function HarveyMark() {
  return (
    <div className="flex items-center gap-3">
      <span
        aria-hidden="true"
        className="grid size-9 place-items-center rounded-xl bg-primary font-serif text-xl text-primary-foreground"
      >
        h.
      </span>
      <span className="font-serif text-xl text-foreground">Harvey</span>
    </div>
  )
}

export function SiteHeader({
  title,
  sidebarControl,
}: {
  title: string
  sidebarControl: React.ReactNode
}) {
  const { resolvedTheme, setTheme } = useTheme()
  return (
    <header className="shrink-0 border-b border-border/60">
      <div className="chat-column flex h-14 min-w-0 items-center gap-2">
        {sidebarControl}
        <h1 className="min-w-0 flex-1 truncate px-1 text-sm font-medium">
          {title}
        </h1>
        <Button
          variant="ghost"
          size="icon"
          aria-label="Toggle color theme"
          onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
        >
          <SunIcon className="hidden dark:block" />
          <MoonIcon className="dark:hidden" />
        </Button>
      </div>
    </header>
  )
}
