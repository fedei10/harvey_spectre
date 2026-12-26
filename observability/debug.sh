#!/usr/bin/env bash
# Only read structured diagnostic events. Never print arbitrary Docker output.
set -euo pipefail
query='{job="harvey"}'
case "${1:-}" in
  --errors) query+=' | json | outcome="error" or outcome="interrupted" or status >= 400 or failed="true" or event=~"model_error|stream_error|exception|unseen_citations"' ;;
  "") ;;
  *) [[ $1 =~ ^[0-9a-f-]{36}$ ]] || { echo 'Expected request UUID or --errors' >&2; exit 2; }
     query+=" |= \"$1\"" ;;
esac
curl -fsSG http://127.0.0.1:3100/loki/api/v1/query_range --data-urlencode "query=$query" \
  --data-urlencode 'since=24h' --data-urlencode "limit=${LIMIT:-100}" |
  jq -c '[.data.result[].values[]] | sort_by(.[0])[] | {ts_ns: .[0]} + (.[1] | fromjson)'
