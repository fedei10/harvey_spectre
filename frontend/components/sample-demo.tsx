"use client"
import Link from "next/link"
import { useEffect, useRef, useState } from "react"
import { ArrowRight, ArrowUpRight } from "lucide-react"
import { Mascot } from "./brand"
import { useLanguage } from "@/lib/use-language"
import { route } from "@/lib/language"

const TYPE_MS = 26
const HOLD_MS = 4200

export function SampleDemo() {
  const { lang, t } = useLanguage()
  const question = t(
    "Comment savoir si une loi a été modifiée ?",
    "كيف أعرف ما إذا تم تنقيح قانون؟"
  )
  const answer = t(
    "Retrouvez le texte initial, puis vérifiez quels articles ont été modifiés et à partir de quand.",
    "ارجع إلى النص الأصلي، ثم تحقّق من الفصول التي نُقّحت وتاريخ تطبيقها."
  )
  // Typed text goes straight to the DOM: a React render per character
  // blocked the main thread for over a second on mobile.
  const qRef = useRef<HTMLSpanElement>(null)
  const aRef = useRef<HTMLSpanElement>(null)
  const [typing, setTyping] = useState<"q" | "a" | null>(null)
  const [agent, setAgent] = useState(false)
  const [source, setSource] = useState(false)
  const bodyRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let alive = true
    let timer = 0
    // One pending timer at a time; cleanup clears it, so the loop just stops.
    const wait = (ms: number) =>
      new Promise<void>((done) => {
        timer = window.setTimeout(done, ms)
      })
    const setQ = (text: string) => {
      if (qRef.current) qRef.current.textContent = text || " "
    }
    const setA = (text: string) => {
      if (aRef.current) aRef.current.textContent = text
    }
    const type = async (show: (text: string) => void, text: string) => {
      for (let i = 1; i <= text.length && alive; i++) {
        show(text.slice(0, i))
        await wait(TYPE_MS)
      }
    }
    const play = async () => {
      if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
        setQ(question)
        setA(answer)
        setAgent(true)
        setSource(true)
        return
      }
      while (alive) {
        // Replay the body's fade-in for each new question.
        bodyRef.current?.getAnimations().forEach((a) => (a.currentTime = 0))
        setQ("")
        setA("")
        setTyping("q")
        setAgent(false)
        setSource(false)
        await wait(450)
        await type(setQ, question)
        await wait(300)
        setAgent(true)
        setTyping("a")
        await wait(400)
        await type(setA, answer)
        await wait(350)
        setTyping(null)
        setSource(true)
        await wait(HOLD_MS)
      }
    }
    play()
    return () => {
      alive = false
      window.clearTimeout(timer)
    }
  }, [question, answer])

  return (
    <div className={source ? "sample is-verified" : "sample"}>
      <span className="stamp" aria-hidden="true">
        {t("VÉRIFIÉ", "موثّق")}
      </span>
      <div className="sample-bar">
        <span className="sample-tab">
          <span className="status-dot" />{" "}
          {t("Dossier N° 001 · Question", "ملف رقم ٠٠١ · سؤال")}
        </span>
        <span className="sample-sources">
          {t("JORT · Codes · Web", "الرائد الرسمي · المجلات · الويب")}
        </span>
        <Link href={route(lang, "demo")}>
          {t("Voir la démo", "شاهد العرض")} <ArrowRight size={13} />
        </Link>
      </div>
      <div className="sample-body" ref={bodyRef}>
        <p className="sample-question">
          <span ref={qRef}> </span>
          {typing === "q" && <span className="caret" aria-hidden="true" />}
        </p>
        <div
          className={`sample-agent ${agent ? "is-shown" : "is-pending"}`}
          aria-hidden={!agent}
        >
          <Mascot size={30} />
          9anounji
        </div>
        <p className="sample-answer">
          <span ref={aRef} />
          {typing === "a" && <span className="caret" aria-hidden="true" />}
        </p>
        <Link
          className={`sample-source ${source ? "is-shown" : "is-pending"}`}
          href={route(lang, "bibliotheque/journal-officiel")}
          // Revealed every cycle: a viewport prefetch on each reveal blocked the main thread.
          prefetch={false}
          tabIndex={source ? undefined : -1}
          aria-hidden={!source}
        >
          <span className="kicker">
            {t("[1] Exemple de source officielle", "[١] مثال على مصدر رسمي")}
          </span>
          <strong>
            {t(
              "Journal officiel de la République tunisienne",
              "الرائد الرسمي للجمهورية التونسية"
            )}
          </strong>
          <span>
            {t("Consulter la fiche du JORT", "عرض بطاقة الرائد الرسمي")}{" "}
            <ArrowUpRight size={14} aria-hidden="true" />
          </span>
        </Link>
        <small>
          {t(
            "Corpus juridique · Recherche web",
            "النصوص القانونية · البحث على الويب"
          )}
        </small>
      </div>
    </div>
  )
}
