"use client"

import * as React from "react"
import { ChevronDownIcon, CpuIcon, RouteIcon } from "lucide-react"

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
  PromptInputProvider,
  PromptInputSubmit,
  PromptInputTextarea,
  PromptInputTools,
  usePromptInputController,
} from "@/components/ai-elements/prompt-input"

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
  onSubmit: (text: string, model?: string) => void
  onStop: () => void
}) {
  const [model, setModel] = React.useState<Model>()

  return (
    <PromptInputProvider>
      <PromptInput
        className="prompt-surface"
        aria-label="Chat message"
        onSubmit={({ text }) => {
          // Throwing keeps the draft in the textarea instead of clearing it.
          if (status !== "ready" || !text.trim())
            throw new Error("Not ready to send")
          onSubmit(text.trim(), model?.id)
        }}
      >
        <PromptInputBody>
          <PromptInputTextarea
            placeholder="Ask Harvey anything…"
            aria-label="Message Harvey"
            className="max-h-48 min-h-20 px-5 pt-4"
          />
        </PromptInputBody>
        <PromptInputFooter className="px-3 pb-3">
          <PromptInputTools>
            <ModelPicker model={model} onSelect={setModel} />
            <span className="hidden text-[11px] text-muted-foreground sm:inline">
              Shift + Enter for a new line
            </span>
          </PromptInputTools>
          <SubmitButton status={status} onStop={onStop} />
        </PromptInputFooter>
      </PromptInput>
    </PromptInputProvider>
  )
}

function SubmitButton({
  status,
  onStop,
}: {
  status: Status
  onStop: () => void
}) {
  const { textInput } = usePromptInputController()
  return (
    <PromptInputSubmit
      status={status}
      onStop={onStop}
      aria-label={status === "ready" ? "Send message" : "Stop generating"}
      disabled={status === "ready" && !textInput.value.trim()}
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
        aria-label={`Choose a model. Current model: ${model?.name || model?.id || "Default"}`}
        render={<PromptInputButton size="sm" className="max-w-48 gap-1.5" />}
      >
        <CpuIcon aria-hidden="true" data-icon="inline-start" />
        <span className="truncate">
          {model?.name || model?.id || "Default"}
        </span>
        <ChevronDownIcon aria-hidden="true" data-icon="inline-end" />
      </ModelSelectorTrigger>
      <ModelSelectorContent title="Choose a model" className="sm:max-w-lg">
        <div className="px-4 pt-4 pr-12 pb-2">
          <h2 className="text-sm font-semibold">Choose a model</h2>
        </div>
        <ModelSelectorInput
          placeholder="Search models or providers…"
          aria-label="Search models or providers"
          autoFocus
        />
        <ModelSelectorList
          className="max-h-[min(25rem,50dvh)] px-2 pb-2"
          label="Available models"
        >
          {catalogStatus === "ready" && (
            <ModelSelectorEmpty>No matching models</ModelSelectorEmpty>
          )}
          <ModelSelectorGroup heading="Routing">
            <ModelSelectorItem
              value="Use backend default"
              keywords={["default", "routing"]}
              data-checked={!model}
              className="min-h-11 gap-3 px-3"
              onSelect={() => selectModel()}
            >
              <RouteIcon aria-hidden="true" />
              <div className="flex min-w-0 flex-1 flex-col">
                <ModelSelectorName>Default</ModelSelectorName>
                <span className="text-xs text-muted-foreground">
                  Use the backend’s configured model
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
            Loading FreeLLM models…
          </p>
        )}
        {catalogStatus === "error" && (
          <div className="flex items-center justify-between gap-2 px-4 py-2">
            <p role="status" className="text-sm text-muted-foreground">
              Could not load FreeLLM models
            </p>
            <PromptInputButton
              size="sm"
              onClick={() => setRetry((previous) => previous + 1)}
            >
              Retry
            </PromptInputButton>
          </div>
        )}
      </ModelSelectorContent>
    </ModelSelector>
  )
}
