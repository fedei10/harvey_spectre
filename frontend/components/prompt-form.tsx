"use client"

import * as React from "react"
import {
  ChevronDownIcon,
  CpuIcon,
  PaperclipIcon,
  RouteIcon,
  TelescopeIcon,
  XIcon,
} from "lucide-react"

import {
  ModelSelector,
  ModelSelectorContent,
  ModelSelectorGroup,
  ModelSelectorEmpty,
  ModelSelectorInput,
  ModelSelectorItem,
  ModelSelectorList,
  ModelSelectorName,
  ModelSelectorTrigger,
} from "@/components/ai-elements/model-selector"
import {
  PromptInput,
  PromptInputBody,
  PromptInputButton,
  PromptInputFooter,
  PromptInputSubmit,
  PromptInputTextarea,
  PromptInputTools,
} from "@/components/ai-elements/prompt-input"

import { documentError } from "@/lib/agent-results"
import type { TurnOptions } from "@/lib/chat-stream"
import { useLanguage } from "@/lib/use-language"

type Model = { id: string; name?: string; provider?: string }

function modelGroup(entry: Model) {
  if (
    entry.id === "auto" ||
    entry.id === "fusion" ||
    entry.id.startsWith("auto:")
  ) {
    return "Routing"
  }
  return (
    entry.provider ||
    (entry.id.includes("/") ? entry.id.split("/")[0] : "FreeLLM")
  )
}

type Status = "ready" | "submitted" | "streaming"

export function PromptForm({
  status,
  onSubmit,
  onStop,
}: {
  status: Status
  onSubmit: (text: string, model?: string, options?: TurnOptions) => void
  onStop: () => void
}) {
  const { t } = useLanguage()
  const [model, setModel] = React.useState<Model>()
  const [draft, setDraft] = React.useState("")
  const [research, setResearch] = React.useState(false)
  const [attached, setAttached] = React.useState<{
    name: string
    text: string
    truncated: boolean
  }>()
  const [reading, setReading] = React.useState(false)
  const [fileError, setFileError] = React.useState<string>()
  const file = React.useRef<HTMLInputElement>(null)

  async function attach(selected: File) {
    setFileError(undefined)
    setAttached(undefined)
    if (selected.size > 5 * 1024 * 1024) return setFileError("too_large")
    setReading(true)
    try {
      const response = await fetch("/api/documents", {
        method: "POST",
        headers: { "Content-Type": "application/octet-stream" },
        body: selected,
      })
      if (!response.ok) return setFileError(await response.text())
      setAttached({ name: selected.name, ...(await response.json()) })
    } catch {
      setFileError("failed")
    } finally {
      setReading(false)
    }
  }

  return (
    <PromptInput
      className="prompt-surface"
      aria-label={t("Message", "الرسالة")}
      onSubmit={({ text }) => {
        // Throwing keeps the draft in the textarea instead of clearing it.
        if (status !== "ready" || reading || !(text.trim() || attached))
          throw new Error("Not ready to send")
        const question =
          text.trim() ||
          t(
            "Analyse ce document clause par clause : quelles clauses posent problème, et que dit la loi ?",
            "حلّل هذه الوثيقة بنداً بنداً: ما هي البنود الإشكالية وماذا يقول القانون؟"
          )
        onSubmit(
          attached ? `${question}\n\n📎 ${attached.name}` : question,
          model?.id,
          {
            ...(research && { mode: "research" as const }),
            ...(attached && { document: attached.text }),
          }
        )
        setDraft("")
        setAttached(undefined)
        setFileError(undefined)
      }}
    >
      {(attached || reading || fileError) && (
        <div className="composer-attachment" role="status">
          {reading && t("Lecture du document…", "جارٍ قراءة الوثيقة…")}
          {fileError && t(...documentError(fileError))}
          {attached && (
            <>
              <strong>{attached.name}</strong>
              <button
                type="button"
                onClick={() => setAttached(undefined)}
                aria-label={t("Retirer le document", "إزالة الوثيقة")}
              >
                <XIcon size={15} />
              </button>
              {attached.truncated && (
                <span>
                  {t(
                    "Document long : seul le début sera analysé.",
                    "وثيقة طويلة: سيُحلَّل جزؤها الأول فقط."
                  )}
                </span>
              )}
              <span>
                {t(
                  "Son texte sera transmis à des fournisseurs d’IA externes et conservé avec la discussion. Retirez les données personnelles.",
                  "سيُرسل نصها إلى مزوّدي ذكاء اصطناعي خارجيين ويُحفظ مع المحادثة. احذف المعطيات الشخصية."
                )}
              </span>
            </>
          )}
        </div>
      )}
      <PromptInputBody>
        <PromptInputTextarea
          placeholder={t(
            "Posez une question sur le droit tunisien…",
            "اطرح سؤالاً حول القانون التونسي…"
          )}
          aria-label={t("Message à 9anounji", "رسالة إلى قانونجي")}
          className="max-h-48 min-h-12 px-5 pt-4"
          value={draft}
          onChange={(event) => setDraft(event.currentTarget.value)}
        />
      </PromptInputBody>
      <PromptInputFooter className="px-3 pb-3">
        <PromptInputTools>
          <ModelPicker model={model} onSelect={setModel} />
          <input
            ref={file}
            type="file"
            hidden
            data-testid="document-input"
            accept=".pdf,.docx,.txt,.md"
            onChange={(event) => {
              const selected = event.currentTarget.files?.[0]
              event.currentTarget.value = "" // the same file can be chosen again
              if (selected) void attach(selected)
            }}
          />
          <PromptInputButton
            size="sm"
            disabled={reading}
            aria-label={t("Joindre un document", "إرفاق وثيقة")}
            title={t("Joindre un document", "إرفاق وثيقة")}
            onClick={() => file.current?.click()}
          >
            <PaperclipIcon aria-hidden="true" />
          </PromptInputButton>
          <PromptInputButton
            size="sm"
            variant={research ? "secondary" : "ghost"}
            aria-pressed={research}
            aria-label={t("Recherche approfondie", "بحث معمّق")}
            title={t("Recherche approfondie", "بحث معمّق")}
            onClick={() => setResearch((on) => !on)}
          >
            <TelescopeIcon aria-hidden="true" />
            <span className="hidden sm:inline">
              {t("Approfondie", "معمّق")}
            </span>
          </PromptInputButton>
          <span className="hidden text-[11px] text-muted-foreground lg:inline">
            {t("Maj + Entrée pour un saut de ligne", "Shift + Enter لسطر جديد")}
          </span>
        </PromptInputTools>
        <SubmitButton
          status={status}
          onStop={onStop}
          canSend={!reading && Boolean(draft.trim() || attached)}
        />
      </PromptInputFooter>
    </PromptInput>
  )
}

function SubmitButton({
  status,
  onStop,
  canSend,
}: {
  status: Status
  onStop: () => void
  canSend: boolean
}) {
  const { t } = useLanguage()
  return (
    <PromptInputSubmit
      status={status}
      onStop={onStop}
      aria-label={
        status === "ready" ? t("Envoyer", "إرسال") : t("Arrêter", "إيقاف")
      }
      disabled={status === "ready" && !canSend}
    />
  )
}

function ModelPicker({
  model,
  onSelect,
}: {
  model?: Model
  onSelect: (model?: Model) => void
}) {
  const { t } = useLanguage()
  const [open, setOpen] = React.useState(false)
  const [models, setModels] = React.useState<Model[]>([])
  const [catalogStatus, setCatalogStatus] = React.useState<
    "loading" | "ready" | "error"
  >("loading")
  const [retry, setRetry] = React.useState(0)

  React.useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    async function loadModels() {
      setCatalogStatus("loading")
      try {
        const response = await fetch("/api/models", {
          signal: controller.signal,
        })
        if (!response.ok) throw new Error("Could not load FreeLLM models")
        const catalog = await response.json()
        if (!controller.signal.aborted) {
          setModels(catalog)
          setCatalogStatus("ready")
        }
      } catch {
        if (!controller.signal.aborted) setCatalogStatus("error")
      }
    }
    void loadModels()
    return () => controller.abort()
  }, [open, retry])

  const groups = new Map<string, Model[]>()
  for (const entry of models) {
    const group = modelGroup(entry)
    const entries = groups.get(group) ?? []
    entries.push(entry)
    groups.set(group, entries)
  }

  const routing = groups.get("Routing") ?? []
  groups.delete("Routing")

  function selectModel(entry?: Model) {
    onSelect(entry)
    setOpen(false)
  }

  function renderModel(entry: Model, Icon = CpuIcon) {
    const name = entry.name || entry.id
    return (
      <ModelSelectorItem
        key={entry.id}
        value={entry.id}
        keywords={[name, modelGroup(entry)]}
        data-checked={entry.id === model?.id}
        className="min-h-11 gap-3 px-3"
        onSelect={() => selectModel(entry)}
      >
        <Icon aria-hidden="true" />
        <div className="flex min-w-0 flex-1 flex-col">
          <ModelSelectorName>{name}</ModelSelectorName>
          {name !== entry.id && (
            <span className="truncate text-xs text-muted-foreground">
              {entry.id}
            </span>
          )}
        </div>
      </ModelSelectorItem>
    )
  }

  return (
    <ModelSelector open={open} onOpenChange={setOpen}>
      <ModelSelectorTrigger
        aria-label={t("Choisir un modèle", "اختر نموذجاً")}
        render={<PromptInputButton size="sm" className="max-w-48 gap-1.5" />}
      >
        <CpuIcon aria-hidden="true" data-icon="inline-start" />
        <span className="truncate">
          {model?.name || model?.id || t("Par défaut", "تلقائي")}
        </span>
        <ChevronDownIcon aria-hidden="true" data-icon="inline-end" />
      </ModelSelectorTrigger>
      <ModelSelectorContent
        title={t("Choisir un modèle", "اختر نموذجاً")}
        className="sm:max-w-lg"
      >
        <div className="px-4 pt-4 pr-12 pb-2">
          <h2 className="text-sm font-semibold">
            {t("Choisir un modèle", "اختر نموذجاً")}
          </h2>
        </div>
        <ModelSelectorInput
          placeholder={t("Rechercher un modèle…", "ابحث عن نموذج…")}
          aria-label={t("Rechercher un modèle", "البحث عن نموذج")}
          autoFocus
        />
        <ModelSelectorList
          className="max-h-[min(25rem,50dvh)] px-2 pb-2"
          label={t("Modèles disponibles", "النماذج المتاحة")}
        >
          {catalogStatus === "ready" && (
            <ModelSelectorEmpty>
              {t("Aucun modèle", "لا يوجد نموذج مطابق")}
            </ModelSelectorEmpty>
          )}
          <ModelSelectorGroup heading={t("Routage", "التوجيه")}>
            <ModelSelectorItem
              value="Use backend default"
              keywords={["default", "routing"]}
              data-checked={!model}
              className="min-h-11 gap-3 px-3"
              onSelect={() => selectModel()}
            >
              <RouteIcon aria-hidden="true" />
              <div className="flex min-w-0 flex-1 flex-col">
                <ModelSelectorName>
                  {t("Par défaut", "تلقائي")}
                </ModelSelectorName>
                <span className="text-xs text-muted-foreground">
                  {t("Utiliser le modèle configuré", "استخدم النموذج المضبوط")}
                </span>
              </div>
            </ModelSelectorItem>
            {routing.map((entry) => renderModel(entry, RouteIcon))}
          </ModelSelectorGroup>
          {[...groups]
            .sort(([a], [b]) => a.localeCompare(b))
            .map(([provider, entries]) => (
              <ModelSelectorGroup key={provider} heading={provider}>
                {entries.map((entry) => renderModel(entry))}
              </ModelSelectorGroup>
            ))}
        </ModelSelectorList>
        {catalogStatus === "loading" && (
          <p role="status" className="px-4 py-3 text-sm text-muted-foreground">
            {t("Chargement des modèles…", "جارٍ تحميل النماذج…")}
          </p>
        )}
        {catalogStatus === "error" && (
          <div className="flex items-center justify-between gap-2 px-4 py-2">
            <p role="status" className="text-sm text-muted-foreground">
              {t("Modèles indisponibles", "النماذج غير متاحة")}
            </p>
            <PromptInputButton
              size="sm"
              onClick={() => setRetry((previous) => previous + 1)}
            >
              {t("Réessayer", "إعادة المحاولة")}
            </PromptInputButton>
          </div>
        )}
      </ModelSelectorContent>
    </ModelSelector>
  )
}
