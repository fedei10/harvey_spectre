---
pretty_name: Laws of Tunisia
license: other
license_name: tn-jort
language:
- fr
task_categories:
- text-retrieval
tags:
- legal
- law
- tunisia
- official-texts
size_categories:
- 1K<n<10K
configs:
- config_name: laws
  data_files: data/laws.parquet
  default: true
- config_name: articles
  data_files: data/articles.parquet
---

# Laws of Tunisia

Research snapshot of official legislation collected from **Journal Officiel (IORT/JORT; iort.gov.tn / ocr.jort.tn)**.

**Not legal advice.** Official gazettes / government portals prevail over this corpus.

## Snapshot

| Field | Value |
| --- | --- |
| Snapshot date | 2026-11-07 |
| Coverage | catalog-backed incomplete |
| Source | Journal Officiel (IORT/JORT; iort.gov.tn / ocr.jort.tn) |
| Collector | `scrapers/collect_tn.py` |
| Laws / instruments | 9530 |
| Articles | 98506 |
| Language | fr |
| Jurisdiction | Tunisia |
| License | `tn-jort` |

## Contents

- `data/laws.parquet` — one row per instrument (id, title, full text, dates, status, identifiers, article count, source URL).
- `data/articles.parquet` — one row per article/section (`law_id`, article number, title, text, source URL).
- `scrapers/collect_tn.py` — research collector used to build this snapshot.
- `scrapers/common.py` — shared collector helpers.
- `scrapers/world_lib.py` — shared fetch (live official URL, Wayback fallback).
- `scrapers/archive_fallbacks.py` — Wayback / Common Crawl CDX helpers.

## License / reuse

Official government / gazette texts; reuse per public-sector terms of the
source portal. This packaging, metadata, and collector script are provided
for research.

This dataset is **not** an official consolidation and is **not legal advice**.
The official source prevails.

## Notes

tip+31zzh tip+31zzh TN climb (Wayback/CC JORT + fra-OCR); L>=9522
