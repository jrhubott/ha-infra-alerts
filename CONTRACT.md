# Label contract

**Contract version: 1**

What the labels on vmalert and vmalert-logs rules, and on Gatus metrics, mean to this
integration. The rules' owner sets them; this integration only reads them. Any change to what a
label means bumps the version here. A new label is supported here, released and installed
before rules start using it.

## Rule labels (vmalert and vmalert-logs)

| Label | Values | Default | Meaning |
| --- | --- | --- | --- |
| `severity` | `critical`, `warning`, `info` | `warning` | Priority and push level, and the default cadence |
| `audience` | `jason`, `parents`, anything else | `infra` | Notifier: `sensor.notify_group_<audience>`; unknown values go to `infra` |
| `remind` | `4h`, `daily`, `never` | from severity | Reminder cadence (which generator owns the alert) |
| `link` | a path, e.g. `/d/abc/disk?var-host=x` | none | Alert URL is `<link base><link>`; without it, the source's own UI |
| `a2_host` | a canonical host name | none | The host the alert is about (summary, storms, suppression) |
| `a2_item` | free text, e.g. `/var` | none | What on the host (split instances) |
| `a2_split` | `"true"` | off | One alert per (`a2_host`, `a2_item`) instead of one per rule |
| `a2_kind` | `event` | condition | Report once per new instance via `alert2.report`; no all-clear |

The `summary` annotation becomes the alert message. Summaries of one alert are de-duplicated,
joined with `; ` and capped at 1000 characters (300 per instance).

### Severity defaults

| Severity | Priority | Push level | Cadence |
| --- | --- | --- | --- |
| `critical` | high | `critical-first` | `4h` |
| `warning` | medium | (normal) | `daily` |
| `info` | low | `passive` | `never` |

### Titles

A rule name is split into words: `ZfsPoolDegraded` → "ZFS pool degraded". Split instances read
"`<title> · <item> (<host>)`", or "`<title> · <host>`" with no item.

### Special rules

- **`Watchdog`**: an always-firing rule in each ruler (`expr: vector(1)`). It never becomes an
  alert. With the `require_heartbeat_rule` option on, a reply without it firing is rejected as
  suspicious and the source's last good alerts are kept.
- **`HostDown`** (option `host_down_rule`): while it fires for an `a2_host`, other alerts on that
  host are quiet.

## Gatus

Gatus's statuses API has no labels. A Gatus endpoint's host comes from its metrics, through
`extra-labels` in the Gatus config:

```
max by (key, a2_host, a2_item) (last_over_time(gatus_results_endpoint_success{a2_host!=""}[10d]))
```

A push (external) endpoint gets its `a2_host` from a scrape relabel instead, and has a series
only after it pushes. A new mapping for one therefore takes effect at its next push: a job that
pushes weekly shows `unmapped_endpoint` for up to a week.

The mapping is remembered for good, so a Gatus reload (when push endpoints have no series yet)
loses nothing. An endpoint with no mapping gets host `unmapped` and an `unmapped_endpoint`
violation.

Gatus alerts are `warning`, audience `infra`, cadence `daily`, and fire after failing for 110 s.

## Contract checks

`sensor.infra_contract_violations` lists every break of this contract:

| Kind | When |
| --- | --- |
| `missing_label` | a rule has no `severity`, `link` or `a2_host` |
| `unknown_host` | an `a2_host` is not in the canonical host list (option) |
| `split_not_unique` | two firing instances of a split rule share (`a2_host`, `a2_item`) |
| `unmapped_endpoint` | a Gatus endpoint has no `a2_host` |
