import { choose, type Language } from "./language"

export function collections(lang: Language) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return [
    {
      id: "jort",
      tag: t("Publications", "منشورات"),
      title: t("Journal officiel", "الرائد الرسمي"),
      description: t(
        "Numéros du JORT en français et en arabe",
        "أعداد الرائد الرسمي بالعربية والفرنسية"
      ),
      tone: "sage",
    },
    {
      id: "codes",
      tag: t("Textes législatifs", "نصوص تشريعية"),
      title: t("Codes tunisiens", "المجلات التونسية"),
      description: t(
        "Parcourez les codes par matière",
        "تصفّح المجلات حسب الموضوع"
      ),
      tone: "blue",
    },
    {
      id: "decrets",
      tag: t("Textes réglementaires", "نصوص ترتيبية"),
      title: t("Décrets et arrêtés", "الأوامر والقرارات"),
      description: t(
        "Retrouvez les références de publication",
        "اطّلع على مراجع النشر"
      ),
      tone: "apricot",
    },
  ]
}
export function documents(lang: Language) {
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  const archive = "https://jort.tn/view/journal-officiel/" + lang + "/"
  return [
    {
      id: "jort-2021-59",
      group: "jort",
      year: "2021",
      ref: "JORT 59",
      title: t("Journal officiel n° 59", "الرائد الرسمي عدد 59"),
      summary: t(
        "Numéro du 13 juillet 2021, contenant le décret relatif aux catégories de permis de conduire.",
        "عدد 13 جويلية 2021 المتضمّن للأمر المتعلّق بأصناف رخص السياقة."
      ),
      url: archive + "2021/059/",
    },
    {
      id: "code-route",
      group: "codes",
      year: "1999",
      ref: "99-71",
      title: t("Code de la route", "مجلة الطرقات"),
      summary: t(
        "Loi du 26 juillet 1999 portant promulgation du code de la route. Publication originale au JORT n° 61.",
        "قانون مؤرخ في 26 جويلية 1999 يتعلق بإصدار مجلة الطرقات. النص الأصلي منشور بالرائد الرسمي عدد 61."
      ),
      url: archive + "1999/061/loi-99-71/",
    },
    {
      id: "decret-2021-510",
      group: "decrets",
      year: "2021",
      ref: "2021-510",
      title: t("Catégories de permis de conduire", "أصناف رخص السياقة"),
      summary: t(
        "Décret gouvernemental du 18 juin 2021 relatif aux catégories de permis et aux conditions de délivrance, de validité et de renouvellement.",
        "أمر حكومي مؤرخ في 18 جوان 2021 يتعلق بأصناف رخص السياقة وشروط تسليمها وصلوحيتها وتجديدها."
      ),
      url: archive + "2021/059/decret-gouvernemental-2021-510/",
    },
  ]
}
