# Changelog

## 0.1.0 (unreleased)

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
- New: host suppression and event alerts (`a2_kind: event`).
