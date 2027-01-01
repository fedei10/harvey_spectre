# 9anounji — Design System

Visual identity and design rules for the 9anounji web app (`frontend/`).
Read alongside `AGENTS.md` (engineering rules) and `frontend/AGENTS.md`.

## Product

- Tunisian legal research assistant. Answers in **French and Arabic** (`lang=fr|ar`, RTL for Arabic).
- Tone: trustworthy, calm, editorial — a legal research tool, not a generic chatbot.
- Modes: landing/library = Persuade/Read; `/assistant` chat = Operate.

## Color

Defined in `frontend/app/brand.css` (`:root`) and `frontend/app/globals.css` (shadcn tokens).

| Token | Value | Use |
| --- | --- | --- |
| `--cream` | `#faf8f5` | page background |
| `--ink` | `#20394a` | primary text, dark surfaces |
| `--slate` | `#2b4c65` | primary buttons (`.btn.slate`) |
| `--sage` | `#4a7c59` | accent: links, active states, submit button |
| `--soft` | `#52636c` | secondary/muted text |
| `--line` | `#d8deda` | borders |

- Tinted panels: `#e7f0e7` (sage), `#eaf0f7` (blue), `#f8eee7` (apricot), `#ddebd9`/`#eef3e9` (green).
- Dark gradient hero/CTA: `linear-gradient(117deg, #20394a 7%, #244450 49%, #315b55 100%)`.
- Clerk theme variables live in `app/[lang]/layout.tsx` (`colorPrimary: #4A7C59`).

## Typography

- Body/UI: Geist (`--font-sans`) at 15px/1.55; Arabic falls back to NotoArabic.
- **Display face: Georgia serif** for landing headlines (`.landing .hero h1`,
  section `h2`, `.cta-band h2`) — the archival/documentary voice of the
  dossier direction. Arabic reverts to `--font-sans` (Georgia has no Arabic
  coverage). Chat welcome title also uses Georgia.
- Headings: weight 620–650 (sans) / 400–700 (serif), tight leading (~1.07–1.2).
- Kickers/eyebrows: 0.69rem, uppercase, `letter-spacing: 0.12em`, weight 700.
- Welcome title uses a serif (Georgia) for editorial contrast.

## Motion

- Easing token: `--ease-fluid: cubic-bezier(0.32, 0.72, 0, 1)` — iOS-style, use for all transitions.
- Press feedback: `.btn:active` → `scale(0.97)`; cards scale ~0.98–0.995. Feedback on pointer-down.
- Scroll reveals: `components/reveal.tsx` (IntersectionObserver, 22px rise, 0.6s) with staggered `delay`.
- Hero demo: `components/sample-demo.tsx` types a question/answer loop with
  caret, inside a **dossier card** — folder tab ("Dossier · Question"),
  source list, and a rotated `VÉRIFIÉ` stamp that fades in when the answer's
  source lands (`.sample.is-verified .stamp`).
- Landing extras: `.source-strip` (quiet source list under the hero),
  `.collection::before` folder tab, serif `.step-num`.
- Spring/gesture libraries: none — CSS transitions only. `motion` package exists for `ai-elements/shimmer`.
- **Reduced motion is mandatory**: `prefers-reduced-motion` keeps only opacity/color fades; typing demo and caret must render the final state statically.

## Components & surfaces

- Brand CSS classes live in `app/brand.css`: `.btn` (+`.slate`/`.green`/`.light`/`.outline`), `.collection`, `.demo-link`, `.person`, `.step`, `.cta-band`, `.sample*`.
- shadcn/Base UI primitives in `components/ui/` and `components/ai-elements/` (Tailwind v4, tokens in `globals.css`).
- `.site-head` is sticky + translucent (`backdrop-filter: blur(18px) saturate(170%)`).
- Inline `<a>`/`<button>` cards inside CSS grids must be blockified or wrapped carefully — grid items are blockified automatically, plain wrappers are not (see `.collection-cell` fix).

## Accessibility

- Visible `:focus-visible` outline (3px, offset 3px) — never remove.
- Skip link `#main-content` in root layout.
- `prefers-reduced-transparency` → solid header; `prefers-contrast: more` → defined borders.
- Decorative/animated elements get `aria-hidden`; pending states use `visibility:hidden` + `tabIndex={-1}`.

## Verification

- `npm run build`, `npm run typecheck`, `npm run lint` in `frontend/`.
- Visual check: `npm run dev` → `/fr` and `/ar` landing, `/assistant` chat.
