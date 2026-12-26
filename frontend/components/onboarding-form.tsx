"use client"
import { startTransition, useActionState } from "react"
import { saveProfile } from "@/app/[lang]/(app)/onboarding/actions"
import { useLanguage } from "@/lib/use-language"
import { GOALS, PROFILES, STUDY_LEVELS } from "@/lib/profile"

export function OnboardingForm({ back }: { back: string }) {
  const { lang, t } = useLanguage()
  const [failed, action, pending] = useActionState(saveProfile.bind(null, lang, back), false)
  const options = (name: string, list: typeof PROFILES, type: "radio" | "checkbox" = "radio") => (
    <div className="choices">
      {list.map(([value, fr, ar]) => (
        <label key={value}>
          <input type={type} name={name} value={value} required={name === "profile"} />
          {t(fr, ar)}
        </label>
      ))}
    </div>
  )
  return (
    <form
      className="account-form"
      action={action}
      onSubmit={(event) => {
        // React clears a form after its action; keep the answers if saving fails.
        event.preventDefault()
        const data = new FormData(event.currentTarget)
        startTransition(() => action(data))
      }}
    >
      <fieldset>
        <legend>{t("Vous êtes…", "أنت…")}</legend>
        {options("profile", PROFILES)}
      </fieldset>
      {/* Shown by CSS once "law_student" is checked. */}
      <fieldset className="study-level">
        <legend>
          {t("Votre niveau d’études", "مستواك الدراسي")} <small>{t("(facultatif)", "(اختياري)")}</small>
        </legend>
        {options("study_level", STUDY_LEVELS)}
      </fieldset>
      <fieldset>
        <legend>
          {t("Que voulez-vous faire avec 9anounji ?", "ماذا تريد أن تفعل مع قانونجي؟")}{" "}
          <small>{t("(facultatif, plusieurs choix possibles)", "(اختياري، يمكن اختيار أكثر من إجابة)")}</small>
        </legend>
        {options("goals", GOALS, "checkbox")}
      </fieldset>
      <p role="alert" className="onboarding-error">
        {failed &&
          !pending &&
          t(
            "Vos réponses n’ont pas été enregistrées. Réessayez dans un instant.",
            "لم تُحفظ إجاباتك. أعد المحاولة بعد لحظات."
          )}
      </p>
      <button className="btn slate" disabled={pending}>
        {pending ? t("Enregistrement…", "جارٍ الحفظ…") : t("Commencer", "ابدأ")}
      </button>
    </form>
  )
}
