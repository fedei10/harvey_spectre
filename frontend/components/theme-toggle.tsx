"use client"

import { Moon, Sun } from "lucide-react"
import { useTheme } from "next-themes"

/** Both icons render; CSS shows the right one, so server and client markup match. */
export function ThemeToggle({ label }: { label: string }) {
  const { resolvedTheme, setTheme } = useTheme()
  return (
    <button
      type="button"
      className="theme-toggle"
      onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
      aria-label={label}
      title={label}
    >
      <Sun className="theme-icon-dark" size={17} aria-hidden="true" />
      <Moon className="theme-icon-light" size={17} aria-hidden="true" />
    </button>
  )
}
