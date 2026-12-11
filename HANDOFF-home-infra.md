# Handoff to home-infra

Changes the home-infra repo needs for `ha-infra-alerts`. Take each item to a session in that
repo; nothing here edits it. Values in angle brackets are yours to fill in there.

Status: 0.1.0 is installed in Home Assistant (since 2026-12-09) and is the version to record in
home-infra. 0.1.1 is released but not installed yet; once it is, tell home-infra to record it.
Label contract version 1.

## Open

- **Record 0.1.1** in home-infra once it is installed in HA.

## Done (2026-12-10)

1. **Watchdog rules** in both rule files. vmalert uses `vector(1)`. LogsQL has no `vector()`,
   so vmalert-logs uses a `stats count()` with no `by`, which returns one row even when nothing
   matches. **Require the always-firing Watchdog rule** is on in the integration's options.
2. **Gatus heartbeat**: external endpoint `smart-home_infra-alerts`, heartbeat 5 min, alerting
   through Gatus's own provider (not HA), token in the vault as
   `vault_gatus_infra_alerts_push_token`. The endpoint is in **Gatus endpoints to leave out**.
3. **Contract checker**: `scripts/check-alert-contract.py`, in pre-commit and CI, checks both
   rule files against contract version 1. An `a2_host` taken from the query's labels, and a
   split rule relying on one, are warnings, not failures.
4. **Docs and decision record**: `docs/vmalert-rules.md` points to this repo's `CONTRACT.md`;
   the decision record is in `docs/decisions.md`.

The `unmapped_endpoint` violation open on 2026-12-10 is a weekly push job whose mapping was added
on 2026-12-09; it clears after its next push (see `CONTRACT.md`, *Gatus*).

## When the contract changes

Support the new label here, release, install it in HA, and only then let home-infra use it.
Bump the version in `CONTRACT.md` and add an item above for home-infra.
