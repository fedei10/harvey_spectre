export type Language = "fr" | "ar"
export type PageParams = { params: Promise<{ lang: string }> }
export const choose = (lang: string, french: string, arabic: string) =>
  lang === "ar" ? arabic : french
export const route = (lang: string, path = "") =>
  `/${lang}${path ? "/" + path : ""}`
