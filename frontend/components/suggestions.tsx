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
          "Quel est le préavis pour un licenciement ?",
          "ما هي مدة الإعلام المسبق عند الطرد من العمل؟"
        ),
        t(
          "Quel capital minimum pour créer une SARL ?",
          "ما هو رأس المال الأدنى لتأسيس شركة ذات مسؤولية محدودة؟"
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
