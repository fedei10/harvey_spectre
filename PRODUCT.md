# PRODUCT.md — 9anounji (قانونجي)

## What it is

9anounji is an agentic RAG legal-research assistant for **Tunisian law**.
Users ask questions in French or Arabic; the agent searches a curated legal
corpus (laws, decrees, the Journal officiel de la République tunisienne) and
the web, then answers with cited, verifiable sources.

It also **teaches**: it explains legal concepts, helps users find texts and
references, and guides them through Tunisian legislation — not just lookup.

## Audience

Everyone: citizens, students, lawyers, clerks. The interface must be legible
to a non-lawyer first, credible to a professional second.

## Jobs to be done

1. Answer a legal question quickly, in the user's language.
2. Teach — explain concepts and procedures in plain language.
3. Prove trust — every claim traces to an official source (JORT, codes,
   regulatory texts) the user can open.

## Surfaces

- `/` landing (Persuade): explain the offer, prove it works, drive to
  `/assistant` and `/bibliotheque`.
- `/assistant` chat (Operate): the product itself.
- `/bibliotheque` (Read): browse the legal corpus.
- Auth, demo, identity pages.

## Constraints & truths

- Bilingual FR/AR, full RTL support for Arabic.
- Brand world: warm paper ground (`--cream #faf8f5`), deep ink-teal
  (`--ink #20394a`, `--slate #2b4c65`), sage accent (`--sage #4a7c59`).
- Official, archival character matters: Tunisian legal publishing culture
  (JORT, codes, decrees) is the subject's native visual world.
- Never invent legal claims; sources are always shown.
- Mobile-first responsive; `prefers-reduced-motion` respected.
