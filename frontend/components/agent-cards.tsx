"use client"

import * as React from "react"
import {
  CheckIcon,
  CopyIcon,
  DownloadIcon,
  ShieldAlertIcon,
  ShieldCheckIcon,
} from "lucide-react"

import {
  kindLabel,
  letterHtml,
  readCheck,
  readHistory,
  readLetter,
  readPlan,
} from "@/lib/agent-results"
import type { ToolActivity } from "@/lib/chat-stream"
import type { ChatSource } from "@/lib/chat-sources"
import { useLanguage } from "@/lib/use-language"

/** The richer view of a tool result, below its row. */
export function AgentCard({
  activity,
  sources,
  onRead,
}: {
  activity: ToolActivity
  sources: ChatSource[]
  onRead: (source: ChatSource) => void
}) {
  if (activity.state !== "complete") return null
  if (activity.name === "trace_article_history")
    return (
      <HistoryCard output={activity.output} sources={sources} onRead={onRead} />
    )
  if (activity.name === "prepare_letter")
    return <LetterCard output={activity.output} />
  return null
}

export function PlanCard({ activity }: { activity: ToolActivity }) {
  const { t } = useLanguage()
  const questions = readPlan(activity.output)
  if (activity.state === "running")
    return (
      <p className="research-status" role="status">
        {t("Préparation du plan de recherche…", "جارٍ إعداد خطة البحث…")}
      </p>
    )
  if (!questions.length) return null
  return (
    <section className="agent-card">
      <h3>{t("Plan de recherche", "خطة البحث")}</h3>
      <ol className="agent-plan">
        {questions.map((q, i) => (
          <li key={i} dir="auto">
            {q}
          </li>
        ))}
      </ol>
    </section>
  )
}

function HistoryCard({
  output,
  sources,
  onRead,
}: {
  output: unknown
  sources: ChatSource[]
  onRead: (source: ChatSource) => void
}) {
  const { t } = useLanguage()
  const history = readHistory(output)
  if (!history) return null
  return (
    <section className="agent-card">
      <h3>
        {t("Historique de l’article", "تاريخ الفصل")}{" "}
        <bdi>{history.article}</bdi>
      </h3>
      <ol className="agent-timeline">
        {history.events.map((e) => {
          const source = sources.find((s) => s.id === e.id)
          return (
            <li key={e.id} data-kind={e.kind}>
              <span className="agent-timeline-head">
                <strong>{e.year}</strong> {t(...kindLabel(e.kind))}
              </span>
              <bdi>{e.title}</bdi>
              {source && (
                <button type="button" onClick={() => onRead(source)}>
                  {t("Lire le texte", "قراءة النص")}
                  {e.jort && ` · JORT ${Number(e.jort) || e.jort}/${e.year}`}
                </button>
              )}
            </li>
          )
        })}
      </ol>
      <p className="agent-note">
        {t(
          "Relevé automatique du JORT, non vérifié par un juriste. L’absence de texte plus récent ne prouve pas que l’article est en vigueur.",
          "رصد آلي للرائد الرسمي لم يراجعه قانوني. عدم وجود نص أحدث لا يثبت أن الفصل ساري المفعول."
        )}
      </p>
    </section>
  )
}

function LetterCard({ output }: { output: unknown }) {
  const { t } = useLanguage()
  const letter = readLetter(output)
  const [body, setBody] = React.useState(letter?.body ?? "")
  const [approved, setApproved] = React.useState(false)
  const [copied, setCopied] = React.useState(false)
  if (!letter) return null
  const missing = body.match(/\[[^\]\n]*\]/g)?.length ?? 0

  function download() {
    const url = URL.createObjectURL(
      new Blob(["\ufeff", letterHtml({ title: letter!.title, body })], {
        type: "application/msword",
      })
    )
    const link = document.createElement("a")
    link.href = url
    link.download = "lettre-9anounji.doc"
    link.click()
    URL.revokeObjectURL(url)
  }

  return (
    <section className="agent-card">
      <h3 dir="auto">{letter.title}</h3>
      <textarea
        className="agent-letter"
        dir="auto"
        aria-label={t("Texte de la lettre", "نص الرسالة")}
        rows={Math.min(22, body.split("\n").length + 4)}
        value={body}
        readOnly={approved}
        onChange={(e) => setBody(e.currentTarget.value)}
      />
      <div className="agent-actions">
        {approved ? (
          <>
            <button type="button" className="btn slate" onClick={download}>
              <DownloadIcon aria-hidden="true" />
              {t("Télécharger (Word)", "تنزيل (Word)")}
            </button>
            <button
              type="button"
              className="btn outline"
              onClick={() =>
                navigator.clipboard
                  .writeText(body)
                  .then(() => setCopied(true))
                  .catch(() => {})
              }
            >
              <CopyIcon aria-hidden="true" />
              {copied ? t("Copié", "تم النسخ") : t("Copier", "نسخ")}
            </button>
            <button
              type="button"
              className="btn outline"
              onClick={() => {
                setApproved(false)
                setCopied(false)
              }}
            >
              {t("Modifier", "تعديل")}
            </button>
          </>
        ) : (
          <button
            type="button"
            className="btn slate"
            disabled={missing > 0 || !body.trim()}
            onClick={() => setApproved(true)}
          >
            <CheckIcon aria-hidden="true" />
            {t("Valider la lettre", "اعتماد الرسالة")}
          </button>
        )}
      </div>
      <p className="agent-note" role="status">
        {missing > 0
          ? t(
              `Remplacez les champs entre crochets avant de valider (${missing}).`,
              `عوّض الخانات بين معقّفين قبل الاعتماد (${missing}).`
            )
          : t(
              "Relisez la lettre. 9anounji ne l’envoie à personne et ne garde pas vos modifications.",
              "راجع الرسالة. قانونجي لا يرسلها إلى أحد ولا يحفظ تعديلاتك."
            )}
      </p>
    </section>
  )
}

export function CitationCheck({ activity }: { activity: ToolActivity }) {
  const { t } = useLanguage()
  if (activity.state === "running")
    return (
      <p className="research-status" role="status">
        {t("Contrôle des citations…", "جارٍ التحقق من المراجع…")}
      </p>
    )
  const check = readCheck(activity.output)
  if (!check)
    return (
      <p className="citation-check">
        {t(
          "Contrôle automatique indisponible : vérifiez les sources vous-même.",
          "التحقق الآلي غير متاح: راجع المصادر بنفسك."
        )}
      </p>
    )
  const n = check.flagged.length
  const summary = n
    ? t(
        `Contrôle automatique : ${n} affirmation${n > 1 ? "s" : ""} sur ${check.checked} à vérifier`,
        `تحقق آلي: ${n} من ${check.checked} من الأقوال تحتاج إلى مراجعة`
      )
    : t(
        `Contrôle automatique : ${check.checked} affirmation${check.checked > 1 ? "s" : ""} retrouvée${check.checked > 1 ? "s" : ""} dans les sources`,
        `تحقق آلي: ${check.checked} من الأقوال موجودة في المصادر`
      )
  if (!check.flagged.length)
    return (
      <p className="citation-check">
        <ShieldCheckIcon aria-hidden="true" />
        {summary}
      </p>
    )
  return (
    <details className="citation-check" data-flagged>
      <summary>
        <ShieldAlertIcon aria-hidden="true" />
        {summary}
      </summary>
      <ul>
        {check.flagged.map((f, i) => (
          <li key={i} dir="auto">
            <strong>
              {f.verdict === "partial"
                ? t("Partiellement", "جزئياً")
                : t("Non retrouvé", "غير موجود")}
            </strong>{" "}
            — {f.claim}
            {f.reason && <em> {f.reason}</em>}
          </li>
        ))}
      </ul>
    </details>
  )
}
