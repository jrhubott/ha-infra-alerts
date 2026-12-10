# CLAUDE.md

This file guides Claude Code (claude.ai/code) when working in this repository.

## What this repo is

`ha-infra-alerts` is a Home Assistant custom integration (domain `infra_alerts`), installed through
HACS. Every 60 s it polls the owner's monitoring APIs and turns them into entities that Alert2
generators read:
- vmalert and vmalert-logs (`/api/v1/rules`);
- Gatus (`/api/v1/endpoints/statuses`);
- one VictoriaMetrics query for Gatus host labels.

Alert2 stays the alert manager: notifications, ack, snooze, reminders and the UI. This integration
holds no alert policy. Policy comes from labels set upstream in the owner's Ansible repo.

It replaced a Jinja pipeline in HA (`sensor.infra_alerts`, `custom_templates/infra_alerts.jinja`).
Its behaviour is the spec for parity: same keys, so the same `alert2.infra_*` entity ids, same
titles, summaries, delays and storm rules.

## Related repo: home-infra (read-only from here)

`../ansible/home-infra` (relative to this repo) is the Ansible repo. It owns:
- the alert rules: `stacks/telemetry/config/rules.yml` and `rules-logs.yml`;
- Gatus config and `extra-labels`: `stacks/gatus/config/config.yaml`;
- the push-endpoint relabels: `stacks/telemetry/config/scrape.yml`;
- the label contract and canonical host list: `docs/vmalert-rules.md`, *Alert2 labels*;
- the plan and decisions about this integration.

Never edit it from a session here. Anything it needs (new labels in use, the Gatus heartbeat
endpoint, a doc or decision) goes into `HANDOFF-home-infra.md` for a session in that repo.

**Contract changes go integration first:** support a new label here, release, install, and only
then let home-infra start using it. Bump the contract version in `CONTRACT.md` on any change to
what labels mean.

## Commands

```bash
uv venv && uv pip install -r requirements_test.txt   # once per clone
uv run pytest                                        # tests (the bar for every change)
uv run pytest --cov=custom_components/infra_alerts   # coverage
uv run ruff check . && uv run ruff format --check .  # lint and format
docker run --rm -v "$PWD:/github/workspace" ghcr.io/home-assistant/hassfest   # manifest checks, as CI runs them
```

CI (GitHub Actions) runs hassfest, HACS validation, ruff and pytest. A change is done only when
all four pass.

## Layout

- `custom_components/infra_alerts/`
  - `__init__.py`, `manifest.json`, `config_flow.py` (config and options flows)
  - `coordinator.py`: polling, per-source health, the last-good copies
  - `logic/`: pure functions, no HA imports (keys, titles, policy, split, storm, suppression,
    Gatus parsing, the contract check). Most tests target this
  - `store.py`: everything persisted through HA's `Store`
  - entity platforms
- `tests/`: `tests/logic/` (plain pytest) and `tests/ha/`
  (pytest-homeassistant-custom-component); fixtures in `tests/fixtures/`.
- `examples/infra_alerts.yaml`: the Alert2 generator YAML for HA. Keep it in step with the
  entities.
- `README.md`, `CONTRACT.md`, `CHANGELOG.md`, `HANDOFF-home-infra.md`.

## Design rules

1. **Never lose or invent an alert.**
   - A failed, partial or suspicious reply keeps that source's last good entries:
     - a rule count far below the last good one;
     - the `Watchdog` rule missing, when required.
   - A source's health is computed apart from the alert logic, so an exception or a stall
     still raises the watchdog.
2. **Entity ids are a contract.** `alert2.infra_<key>` ids carry ack state and history. Keys
   follow these derivations; changing one is a breaking change that needs the owner's OK:
   - snake case with the two regexes, then `slugify`;
   - `_<source>` on a name both rulers use;
   - `slugify("<key> <a2_host> <a2_item>")` for split instances;
   - `gatus_<slug>`, `<rule>_storm`, `<source>_unreachable`.
3. **No policy in code.** Severity, audience, cadence, host and item come from labels, as
   described in `CONTRACT.md`. Defaults match `alert_policy.jinja` in HA:
   - severity: `critical` → priority high, `critical-first`, every 4 h;
   - `warning` → medium, normal push, daily;
   - `info` → low, passive, never.
4. **State lives in `Store`, not in attributes.** No entity attribute over 16 KB. Persisted:
   - split instances (pruned after 30 days quiet);
   - storms and suppression;
   - Gatus first-failure times;
   - Gatus label memory (kept for good);
   - last good replies.
5. **Generators stay logic-free.** There is one generator per cadence, because Alert2 can't
   template `reminder_frequency_mins`. Check any Alert2 behaviour against its source
   (`custom_components/alert2/` in HA) before relying on it.
6. **Small and boring.**
   - Pure functions with type hints; one API client class per source.
   - No dependencies beyond HA's bundled `aiohttp`.
   - The smallest change that does the job; no options nobody asked for.
   - Comments say why, not what.

## Privacy: this repo is public

- No real hostnames, IPs, domains (`.home`, the owner's public domain), guest names, user names or log text
  in code, tests, fixtures, docs, commit messages or issue text. URLs, the Grafana base, the
  canonical host list and the heartbeat URL come from the config flow.
- Fixtures are synthetic or scrubbed. Real API captures go only in `captures/` (git-ignored),
  for reference.
- No secret values anywhere. The Gatus heartbeat token is entered in the config flow; its home
  is the home-infra vault (`vault_gatus_<endpoint>_push_token`).
- No unauthenticated HTTP views: HA is published to the internet. Health goes out as a push to
  Gatus, never as an endpoint for others to probe.

## Working with Home Assistant

- Use the home-assistant MCP tools. Reading states, files and logs is fine.
- Any write needs the owner's explicit yes for that step, after showing what will change.
  Writes include files, helpers, reloads, restarts and HACS installs or updates.
- Before any switch or risky update, the owner snapshots VM 107 (disk only:
  `qm snapshot 107 <name>` on pve-01). Rolling back to it returns *all* of HA to that moment,
  so it is the last resort after reinstalling the previous release through HACS.
- After a release is installed, verify against live data:
  - the entities match what vmalert and Gatus report;
  - the alerts firing before still fire under the same `alert2.infra_*` ids;
  - the watchdog fires against a dead URL;
  - Gatus sees the heartbeat.

## Git and releases

- Commit subject: `<area>: <what>` (e.g. `coordinator: …`, `logic: …`, `docs: …`). One logical
  change per commit, with its tests and docs.
- Never create the GitHub repo, push, tag or publish a release without the owner's explicit yes.
  Releases use the owner's `software-release` skill. Every release updates `CHANGELOG.md`, and
  `CONTRACT.md` when labels change.
- After a release is installed in HA, add to `HANDOFF-home-infra.md` the version to record
  in home-infra.
