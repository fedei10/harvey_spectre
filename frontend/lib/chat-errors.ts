type Pair = readonly [fr: string, ar: string]

const known: [RegExp, Pair][] = [
  [
    /too many requests|rate limit/i,
    ["Trop de demandes. Patientez un instant, puis réessayez.", "طلبات كثيرة. انتظر قليلاً ثم أعد المحاولة."],
  ],
  [
    /login required|authenticat|session/i,
    ["Votre session a expiré. Reconnectez-vous.", "انتهت جلستك. سجّل الدخول من جديد."],
  ],
  [
    /too long|timed out/i,
    ["La réponse a pris trop de temps. Réessayez.", "استغرقت الإجابة وقتاً طويلاً. أعد المحاولة."],
  ],
  [
    /narrower question/i,
    ["La recherche n’a pas abouti. Précisez votre question.", "لم يكتمل البحث. حدّد سؤالك أكثر."],
  ],
]

/** Backend errors are English and name internal services; users see these. */
export function chatErrorText(message: string): Pair {
  return (
    known.find(([pattern]) => pattern.test(message))?.[1] ?? [
      "Une erreur est survenue. Réessayez.",
      "حدث خطأ. أعد المحاولة.",
    ]
  )
}
