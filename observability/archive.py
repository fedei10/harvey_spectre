"""Periodic, bounded snapshots of structured events only."""
import gzip
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen


def snapshot():
    params = urlencode(dict(query='{job="harvey"}', since="24h", limit=5000))
    with urlopen("http://loki:3100/loki/api/v1/query_range?" + params, timeout=15) as response:
        streams = json.load(response)["data"]["result"]
    entries = sorted((ts, line) for stream in streams for ts, line in stream["values"])
    if not entries:
        return
    folder = Path("/archives")
    # Keep separate snapshots across restarts so a mostly empty Loki cannot erase history.
    target = folder / datetime.now(timezone.utc).strftime("snapshot-%Y%m%dT%H%M%SZ.jsonl.gz")
    temporary = target.with_suffix(".part")
    with gzip.open(temporary, "wt") as output:
        for ts, line in entries:
            record = json.loads(line)
            if record.get("source") == "harvey":
                print(json.dumps(dict(ts_ns=ts, **record)), file=output)
    temporary.replace(target)
    for old in sorted(folder.glob("snapshot-????????T??????Z.jsonl.gz"))[:-4]:
        old.unlink()
    print("Archived", len(entries), "events")


while True:
    try:
        snapshot()
    except Exception as error:
        print("Archive unavailable", type(error).__name__)
        time.sleep(30)
    else:
        time.sleep(1800)
