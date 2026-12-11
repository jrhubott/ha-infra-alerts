# Infra Alerts

A Home Assistant integration that turns infrastructure alerts into entities for
[Alert2](https://github.com/redstone99/hass-alert2). Every minute it reads:

- vmalert and vmalert-logs (`/api/v1/rules`);
- Gatus (`/api/v1/endpoints/statuses`);
- one VictoriaMetrics query that maps Gatus endpoints to hosts.

Alert2 stays the alert manager: notifications, acknowledgement, snooze, reminders and the UI.
This integration holds no alert policy. Severity, audience, cadence, host and item come from
labels on the rules, as described in [CONTRACT.md](CONTRACT.md).

## What it guarantees

- **No lost alerts.** A source that times out, errors, returns junk, or returns far fewer rules
  than last time keeps its last good alerts. Its watchdog fires after 5 minutes.
- **No invented alerts.** Gatus endpoints fire only after failing for 110 s.
- **A watchdog that works when the poll doesn't.** Each source's health is its own entity, on its
  own 30 s timer. It turns on even if the poll crashes or hangs.
- **Small attributes.** State lives in HA's `Store`; no attribute grows past 16 KB.
- **No exposed endpoints.** Health goes out as an authenticated push to a Gatus external endpoint,
  never as an HTTP view on Home Assistant.

## Install

1. In HACS, add this repository as a custom repository (type: Integration) and install
   **Infra Alerts**. Restart Home Assistant.
2. Settings → Devices & services → Add integration → **Infra Alerts**. Give:
   - the vmalert and vmalert-logs rules URLs (`…/api/v1/rules`);
   - the Gatus statuses URL (`…/api/v1/endpoints/statuses`);
   - the VictoriaMetrics query URL (`…/api/v1/query`);
   - optionally the link base (your Grafana root) and the Gatus heartbeat URL and token.
3. **Reconfigure** changes the source URLs later, keeping all alert state. Open **Configure**
   for the options: canonical hosts, Gatus endpoints to skip, thresholds,
   host suppression.
4. Copy [examples/infra_alerts.yaml](examples/infra_alerts.yaml) into your Alert2 package and
   adjust the `a2_data()` calls to your own notification data.

## Entities

| Entity | State | Used by |
| --- | --- | --- |
| `binary_sensor.infra_alert_<key>` | on while that alert fires | the cadence generators: title, summary, priority, notifier, push_level, buttons, group, url, host, instances |
| `binary_sensor.infra_storm_<rule>` | on while a split rule storms | the storm generator |
| `binary_sensor.infra_source_<source>` | on (problem) when a source is unhealthy | the watchdog generator: `problem`, `ui_url` |
| `sensor.infra_alerts_index` | number of keys | generators, through the `sensor.infra_alerts_keys` copy in the example YAML: attributes `4h`, `daily`, `never`, `storm`, `event` (lists of keys) |
| `sensor.infra_alerts_summary` | number firing | dashboards: `firing`, `sources`, `storms`, `counts` |
| `sensor.infra_contract_violations` | number of violations | you: `by_kind`, `violations` |

`<key>` is also the Alert2 name, so each alert is `alert2.infra_<key>`. Keys are derived as:

- a rule name in snake case, then slugified (`DiskFillingUp` → `disk_filling_up`);
- `_<source>` appended when both rulers use the name (`…_vmalert_logs`);
- `slugify("<key> <a2_host> <a2_item>")` for each instance of a split rule;
- `gatus_<slugified endpoint key>` for Gatus.

Attributes of these entities are left out of the recorder.

**Download diagnostics** (the integration's menu) gives the stored state, each source's health
and the last poll and heartbeat errors. The token and URLs from the config are left out, but the
state still has alert summaries, links and host names: read it before you share it.

## How it behaves

- **Split rules** (`a2_split: "true"`) give one alert per (`a2_host`, `a2_item`). An instance
  stays (off) until it has been quiet for `prune_days` (30), so its ack history survives flaps.
  While its source is down, nothing is pruned.
- **Storms:** when `storm_min` (5) or more instances of one split rule fire at once, those
  instances go quiet (notifier `[]`, all-clear included) and the storm alert notifies instead,
  with the rule's severity and audience.
- **Host suppression:** while the `host_down_rule` (`HostDown`) fires for a host, or a Gatus
  endpoint listed in `host_probes` fails, other alerts on that host (and on its guests, per
  `host_parents`) are quiet. They stay on, with `suppressed_by`; the host-down alert's summary
  lists what it hides.
- **Event rules** (`a2_kind: event`) are reported with `alert2.report` once per new instance,
  with no all-clear. A brand-new event rule waits one poll, so Alert2 has declared it first.
- **Heartbeat:** after each completed poll, a `POST <heartbeat_url>?success=true` with
  `Authorization: Bearer <token>` tells Gatus the integration is alive.
- **Suspicious replies** count as failures: a reply with fewer than `min_rule_ratio` (0.5) of the
  last good rule count, or, with `require_heartbeat_rule` on, one without a firing `Watchdog`
  rule.

## Development

```bash
uv venv && uv pip install -r requirements_test.txt
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

`tests/ha/test_jinja_parity.py` runs the Jinja pipeline this replaced (a scrubbed copy in
`tests/parity/`) through HA's template engine next to the Python port, cycle by cycle, and
compares the results.
