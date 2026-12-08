import { Wordmark, Mascot } from "@/components/brand"
import { choose, type PageParams } from "@/lib/language"
export default async function Identity({ params }: PageParams) {
  const { lang } = await params
  const t = (fr: string, ar: string) => choose(lang, fr, ar)
  return (
    <main id="main-content" className="content-wrap section identity">
      <p className="kicker">
        {t("9anounji / Identité visuelle", "قانونجي / الهوية البصرية")}
      </p>
      <h1>
        {t(
          "Le droit tunisien, à portée de question.",
          "القانون التونسي، أقرب بسؤال."
        )}
      </h1>
      <div className="identity-grid">
        <div className="panel signature">
          <Mascot size={150} />
          <h2>9anounji</h2>
          <strong lang="ar">قانونجي</strong>
        </div>
        <div className="panel gradient">
          <Wordmark dark />
        </div>
      </div>
      <h2>{t("Palette", "الألوان")}</h2>
      <div className="swatches">
        {["#2B4C65", "#4A7C59", "#F5B77E", "#FAF8F5", "#20394A"].map((c) => (
          <div key={c}>
            <i style={{ background: c }} />
            <code>{c}</code>
          </div>
        ))}
      </div>
    </main>
  )
}
