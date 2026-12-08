"""Corpus quality and repair (roadmap Phase I, D01–D17).

Pure functions over validated `LegalSegment` records. Offline commands in
`backend/scripts/` stream the JSONL through them; nothing here touches
Elasticsearch, the graph or the network.
"""
