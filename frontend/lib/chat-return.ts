import { route } from "./language"

/** Only the chat and its conversations: never follow an arbitrary redirect_url. */
export function chatReturn(lang: string, value: unknown) {
  const chat = route(lang === "ar" ? "ar" : "fr", "chat")
  return typeof value === "string" &&
    (value === chat || value.startsWith(chat + "?") || value.startsWith(chat + "/"))
    ? value
    : chat
}
