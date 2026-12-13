# Changelog

## 0.1.2 (2026-12-13)

- Download diagnostics: the stored state, each source's health and the last poll and heartbeat
  errors, with the heartbeat token and the configured URLs left out.
- Reconfigure reloads the integration once, not twice. Each reload leaves every entity
  unavailable for a moment. Home Assistant also warned that the old call stops working in
  2026.12.
- Example generators fall back to `sensor.infra_alerts_index` while `sensor.infra_alerts_keys`
  has no value. A template reload makes the keys sensor unavailable for a moment, and each
  generator threw on `alert2.alert2_error`.

## 0.1.1 (2026-12-10)

- Example generators: an alert keeps its state while its entity is unavailable (integration
  reload, HA restart). Before, the moment read as cleared: an all-clear went out, the alert fired
  again and its ack was lost. The watchdog fires on a missing source sensor after 2 minutes.
- Example generators read `sensor.infra_alerts_keys`, a template sensor holding the last known
  index lists. Before, an integration reload made every generator throw while the index was
  unavailable, and Alert2 notified each throw on `alert2.alert2_error`.

## 0.1.0 (2026-12-09)

First version: a Python port of the `infra_alerts.jinja` pipeline, with the same alert keys,
titles, summaries, delays and storm rules. Label contract version 1.

- Entities per alert, per storm and per source, an index for the Alert2 generators, a summary
  for dashboards and a contract-violations sensor.
- A source that fails, or sends a reply that looks wrong (far fewer rules, or no `Watchdog`
  rule when required), keeps its last good alerts.
- Source health runs on its own timer, apart from the alert logic, so a crash or a stuck poll
  still raises the watchdog.
- State persists in HA's `Store`; the first start seeds it from `sensor.infra_alerts`.
- Heartbeat push to a Gatus external endpoint, with a bearer token.
- Reconfigure step to change the source URLs without losing state.
- Host suppression and event alerts (`a2_kind: event`).
