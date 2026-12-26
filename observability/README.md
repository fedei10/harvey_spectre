# Harvey diagnostics

Open [Grafana](http://127.0.0.1:3030/d/harvey-debug) or query the Grafana connector. The local viewer is anonymous and ports bind to loopback. Use only on a trusted development machine. Alloy has access to Docker's privileged socket. The read-only mount does not restrict Docker API operations.

## Investigate a request

1. Take the X-Request-ID response header from the browser network panel, or find recent failures with `bash observability/debug.sh --errors`.
2. Run `bash observability/debug.sh <uuid>` from the project root. It prints at most 100 structured events by default. In Loki use `{job="harvey"} |= "<uuid>"` with data source UID `harvey-logs`. Proxy elapsed time measures headers. Backend times start at FastAPI. A proxy-only 401 can mean Clerk rejected the session before forwarding.
3. Inspect model attempts, tools, retrieval hits (-1 indicates an exception), circuit state, first token, unseen citations and final outcome. HTTP 200 plus stream_error is a failed turn. Interrupted streams can indicate client cancellation. A tool duration includes time between graph updates.
4. Look up graph_start.run_id in the existing LangSmith project if tracing is enabled. The backend defaults to hiding inputs, outputs and metadata. Review error text and provider settings before using sensitive data. For offline tests set LANGSMITH_TRACING=false. OpenTelemetry records request spans with events and can export to an optional OTEL_EXPORTER_OTLP_TRACES_ENDPOINT (HTTP traces URL). No separate trace server is required.
5. Compare timings with `harvey_container_cpu_percent`, `harvey_container_memory_percent`, `node_memory_MemAvailable_bytes` and `node_filesystem_avail_bytes` in Prometheus UID `harvey-metrics`. Treat missing metrics as unknown.

## Local deployment

Run `bash observability/start.sh` once after changing monitoring configuration. It copies the configuration to ~/.local/share/harvey-monitor because Docker Desktop does not share the external mount. It recreates the monitoring containers, resetting live history. For status run `docker --context desktop-linux compose -f ~/.local/share/harvey-monitor/compose.yaml ps`. The app remains in the original project. Rebuild app images after changing app code or use the existing Compose watch workflow.

Docker Desktop starts with the graphical session. Each monitoring container restarts unless manually stopped. A systemd user timer (harvey-host.timer) refreshes the host textfile and transfers snapshots every 15 seconds. This samples Ubuntu outside Docker Desktop's VM. Check freshness with `stat ~/.local/share/harvey-host/host.prom`.

Loki and Prometheus live storage is volatile, limited to 384 and 512 MiB respectively. Restarting loses live history. Alloy can replay existing Docker logs on startup. The archive container samples the latest 5,000 events from the last day every 30 minutes. The outbox retains four pending snapshots while the SSD is unavailable. Completed files move to /mnt/fedei/linux/observability/archives. Snapshots overlap and are not a complete audit trail. Monitor free space on the SSD. For an immediate snapshot use `bash observability/archive.sh`.

To pause monitoring, stop the monitoring Compose project and the harvey-host.timer user timer. No cloud Grafana credentials are needed.
