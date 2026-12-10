# Handoff to home-infra

Changes the home-infra repo needs for `ha-infra-alerts`. Take each item to a session in that
repo; nothing here edits it. Values in angle brackets are yours to fill in there.

Status: 0.1.0 is installed in Home Assistant (since 2026-12-09) and is the version to record in
home-infra. Label contract version 1, unchanged by 0.1.1.

## 1. Watchdog rules (optional until you turn the option on)

Add an always-firing rule to each ruler, so a reply that silently lost its rule files is caught:

- `stacks/telemetry/config/rules.yml` (vmalert);
- `stacks/telemetry/config/rules-logs.yml` (vmalert-logs).

```yaml
- alert: Watchdog
  expr: vector(1)
  labels:
    severity: info
  annotations:
    summary: Always firing. The infra_alerts integration checks it is there.
```

The integration never makes an alert from it. Once both are deployed, turn on
**Require the always-firing Watchdog rule** in the integration's options.

For vmalert-logs, check that `vector(1)` is valid LogsQL-rule syntax there; if not, use the
cheapest always-true query it accepts.

## 2. Gatus heartbeat endpoint

The integration pushes `success=true` after every completed poll (once a minute). Gatus should
alert, through its own alerting and not through HA, when the pushes stop. In
`stacks/gatus/config/config.yaml`:

```yaml
external-endpoints:
  - name: infra-alerts
    group: smart-home
    token: "{{ vault_gatus_infra_alerts_push_token }}"
    heartbeat:
      interval: 5m
    alerts:
      - type: <your Gatus alert provider, not Home Assistant>
```

- Token: generate one and store it as `vault_gatus_infra_alerts_push_token` in the vault. It is
  entered once in the integration's options (**Gatus heartbeat token**); it never goes in either
  repo in clear.
- Push URL for the options (**Gatus heartbeat URL**):
  `<gatus base>/api/v1/endpoints/smart-home_infra-alerts/external`.
- Add `smart-home_infra-alerts` to the integration's **Gatus endpoints to leave out** option,
  next to the HA LAN endpoint key, so HA does not alert on its own heartbeat.

## 3. Contract checker

Add a check (CI or a lint task) on both rule files, matching `CONTRACT.md` version 1:

- every rule except `Watchdog` has `severity`, `link` and `a2_host` (`a2_host` may come from
  the query's own labels; then check it in the live data, see below);
- `severity` ∈ `critical|warning|info`; `remind`, if set, ∈ `4h|daily|never`;
  `audience`, if set, ∈ `jason|parents|infra`; `a2_kind`, if set, = `event`;
- a rule with `a2_split: "true"` has `a2_item` or a query whose result is unique per host.

The integration's `sensor.infra_contract_violations` checks the live data (unknown hosts,
non-unique split instances, unmapped Gatus endpoints). Its `by_kind` attribute is worth a look
after each rules change.

Open now: one `unmapped_endpoint`, a Gatus endpoint with no `a2_host`. The endpoint key is in
the sensor's `violations` attribute. Give it an `a2_host` in its `extra-labels` in
`stacks/gatus/config/config.yaml`; until then its alert has host `unmapped` and host
suppression skips it.

## 4. Docs and decisions

- `docs/vmalert-rules.md`, *Alert2 labels*: point to this repo's `CONTRACT.md` as the source
  of truth, record contract version 1, and add `a2_kind: event` and the `Watchdog` rule.
- Record the canonical host list there as before; the integration reads its copy from its
  options (paste it into **Canonical a2_host values**).
- Decision record: infra alerts moved from the `sensor.infra_alerts` Jinja pipeline to the
  `infra_alerts` HACS integration. Alert2 ids (`alert2.infra_*`) are unchanged. Contract
  changes go integration first: support the label, release, install, then use it here.
- Record the installed integration version: 0.1.0, installed 2026-12-09.
