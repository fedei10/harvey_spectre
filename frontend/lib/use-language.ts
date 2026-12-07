"use client"
import { useParams } from "next/navigation"
import { choose, type Language } from "./language"

export function useLanguage() {
  const lang: Language = useParams().lang === "ar" ? "ar" : "fr"
  return { lang, t: (fr: string, ar: string) => choose(lang, fr, ar) }
}
