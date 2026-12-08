"use client"
import { ArrowUpRight } from "lucide-react"
import { useLanguage } from "@/lib/use-language"
export function Suggestions({
  onSelect,
  disabled,
}: {
  onSelect: (text: string) => void
  disabled: boolean
}) {
  const { t } = useLanguage()
  return (
    <div className="starter-list">
      {[
        t(
          "Comment savoir si une loi a été modifiée ?",
          "كيف أعرف ما إذا تم تنقيح قانون؟"
        ),
        t(
          "Où retrouver un numéro du Journal officiel ?",
          "أين أجد عدداً من الرائد الرسمي؟"
        ),
      ].map((text) => (
        <button
          className="btn outline"
          key={text}
          disabled={disabled}
          onClick={() => onSelect(text)}
        >
          {text} <ArrowUpRight size={14} aria-hidden="true" />
        </button>
      ))}
    </div>
  )
}
