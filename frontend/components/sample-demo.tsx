"use client"

import Link from "next/link"
import { useEffect, useState } from "react"
import { ArrowUpRight, BookOpen, ChevronDown } from "lucide-react"
import { Mascot } from "./brand"
import { useLanguage } from "@/lib/use-language"
import { route } from "@/lib/language"

const publication =
  "https://www.mehat.gov.tn/wp-content/uploads/2024/02/ccloi.pdf#page=1"

function TypedQuestion({ text }: { text: string }) {
  const [length, setLength] = useState(0)

  useEffect(() => {
    const preference = window.matchMedia("(prefers-reduced-motion: reduce)")
    let count = preference.matches ? text.length : 0
    const timer = window.setInterval(() => {
      count += 2
      setLength(count)
      if (count >= text.length) window.clearInterval(timer)
    }, 40)
    const finish = () => {
      window.clearInterval(timer)
      setLength(text.length)
    }
    preference.addEventListener("change", finish)
    return () => {
      window.clearInterval(timer)
      preference.removeEventListener("change", finish)
    }
  }, [text])

  return (
    <p className="folio-question">
      <span className="folio-measure">{text}</span>
      <span aria-hidden="true">{text.slice(0, length)}</span>
    </p>
  )
}

export function SampleDemo() {
  const { lang, t } = useLanguage()
  return (
    <aside
      className="folio"
      aria-label={t("Dossier de démonstration", "ملف توضيحي")}
    >
      <header className="folio-tab">
        <BookOpen size={16} aria-hidden="true" />
        {t("Dossier de recherche", "ملفّ بحث")}
      </header>
      <div className="folio-sheet">
        <div className="folio-meta">
          <span>{t("Code de la route", "مجلة الطرقات")}</span>
          <Link href={route(lang, "demo")}>
            {t("Voir la démo", "شاهد العرض")} <ArrowUpRight size={14} />
          </Link>
        </div>
        <TypedQuestion
          key={lang}
          text={t(
            "Qu’est-ce qu’une chaussée ?",
            "ما المقصود بلفظ «chaussée» في مجلة الطرقات؟"
          )}
        />
        <div className="folio-agent">
          <Mascot size={25} />
          {t("9anounji", "قانونجي")}
        </div>
        <p className="folio-answer">
          {t(
            "C’est la partie de la route où circulent habituellement les véhicules. C’est le sens donné au mot dans le premier article du Code de la route publié en 1999.",
            "هي الجزء من الطريق الذي تسير فيه العربات عادةً. هذا هو معنى الكلمة في الفصل الأول من مجلة الطرقات المنشورة سنة 1999."
          )}
        </p>
        <details className="folio-evidence">
          <summary>
            <span className="folio-seal" dir="ltr" aria-hidden="true">
              JORT<b>61</b>
            </span>
            <span>
              <strong>
                {t("Lire le passage cité", "اقرأ المقطع المستشهد به")}
              </strong>
              <small>
                {t(
                  "JORT n° 61 · 30 juillet 1999 · p. 1239",
                  "الرائد الرسمي عدد 61 · 30 جويلية 1999 · ص. 1239"
                )}
              </small>
            </span>
            <ChevronDown size={17} aria-hidden="true" />
          </summary>
          <div className="folio-excerpt">
            <p>
              {t(
                "Édition française · Article premier du code",
                "النسخة الفرنسية · الفصل الأول من المجلة"
              )}
            </p>
            <blockquote lang="fr" dir="ltr">
              « Chaussée » :{" "}
              <mark>
                la partie de la route normalement utilisée pour la circulation
                des véhicules.
              </mark>
            </blockquote>
            <a href={publication}>
              {t(
                "Ouvrir la page du JORT (PDF)",
                "افتح صفحة الرائد الرسمي (PDF)"
              )}{" "}
              <ArrowUpRight size={15} />
            </a>
          </div>
        </details>
      </div>
    </aside>
  )
}
