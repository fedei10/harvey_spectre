/** [stored value, French, Arabic]. Values must match backend/app/schemas/profile.py. */
type Option = readonly [value: string, fr: string, ar: string]

export const PROFILES: readonly Option[] = [
  ["law_student", "Étudiant·e en droit", "طالب(ة) قانون"],
  ["legal_professional", "Professionnel·le du droit", "مهني(ة) في القانون"],
  ["academic", "Enseignant·e ou chercheur·se", "مدرّس(ة) أو باحث(ة)"],
  ["business", "Entreprise ou association", "مؤسسة أو جمعية"],
  ["citizen", "Particulier", "مواطن(ة)"],
  ["other", "Autre", "صفة أخرى"],
]

export const STUDY_LEVELS: readonly Option[] = [
  ["bachelor", "Licence", "إجازة"],
  ["master", "Master", "ماجستير"],
  ["doctorate", "Doctorat", "دكتوراه"],
  ["exam", "Préparation d’un concours", "التحضير لمناظرة"],
]

export const GOALS: readonly Option[] = [
  ["rights", "Comprendre mes droits", "فهم حقوقي"],
  ["study", "Réviser mes cours", "مراجعة دروسي"],
  ["research", "Trouver des textes et des références", "البحث عن نصوص ومراجع"],
  ["documents", "Relire un contrat ou un document", "مراجعة عقد أو وثيقة"],
  ["procedures", "Préparer une démarche", "التحضير لإجراء"],
]
