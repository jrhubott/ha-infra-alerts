# Switch-over checklist

From the `sensor.infra_alerts` Jinja package to this integration, without losing an alert or
its ack history. Every step that writes to Home Assistant needs the owner's yes for that step.

## Before

- [ ] Release tagged and on GitHub (owner's yes), `CHANGELOG.md` updated.
- [ ] Snapshot VM 107, disk only: `qm snapshot 107 pre-infra-alerts`.
- [ ] Keep a copy of the current `packages/alert2/infra_alerts.yaml` and
      `custom_templates/infra_alerts.jinja` (they are the rollback).
- [ ] Note which `alert2.infra_*` alerts are on, and which are acked or snoozed.

## Install, side by side

The old package keeps running and notifying; the integration only builds entities.

- [ ] HACS: add the custom repository and install **Infra Alerts**; restart HA.
- [ ] Add the integration **while `sensor.infra_alerts` still exists**: on first start it seeds
      its state from that sensor (split instances, Gatus first-failure times, host labels).
- [ ] Options: canonical hosts; **Gatus endpoints to leave out** = the HA LAN endpoint key
      (and the heartbeat endpoint's key, once it exists).
- [ ] Wait two polls, then check:
  - [ ] `sensor.infra_alerts_index`: the `4h`, `daily`, `never` and `storm` lists equal what
        `infra_keys()` and `infra_storm_keys()` give for the old sensor;
  - [ ] the `binary_sensor.infra_alert_*` that are on are exactly the old sensor's `firing` keys,
        with the same summaries, priorities and notifiers;
  - [ ] the three `binary_sensor.infra_source_*` are off;
  - [ ] `sensor.infra_contract_violations` is understood (each kind explained or fixed).

## Repoint

- [ ] Replace the `alert2:` section of `packages/alert2/infra_alerts.yaml` with
      [examples/infra_alerts.yaml](examples/infra_alerts.yaml) (keep your `a2_data()`).
      Leave the `rest_command:` and `template:` sections for now.
- [ ] Repoint dashboard cards (`lovelace-admin`) from `sensor.infra_alerts` to
      `sensor.infra_alerts_summary`. Its `rules` list is gone: list rules from the
      `binary_sensor.infra_alert_*` entities instead.
- [ ] Reload Alert2 (`alert2.reload`), not a restart.
- [ ] The same `alert2.infra_*` ids exist; the ones on before are still on, still acked or
      snoozed as before, and no all-clear went out.

## Prove the safety nets

- [ ] Watchdog: Infra Alerts → ⋮ → **Reconfigure**, and point the vmalert URL at a dead port
      (same host, port 1). Within about 5 minutes `alert2.infra_vmalert_unreachable` fires,
      and the vmalert alerts that were on stay on. Reconfigure back; the watchdog clears on
      the next poll. Reconfiguring keeps the stored state, and the reload must not flap any
      alert: check that no `alert2.infra_*` turned off and on, and no all-clear went out.
- [ ] Heartbeat: Gatus shows `smart-home_infra-alerts` healthy. Disable the integration for
      longer than the heartbeat interval: Gatus marks it failed and alerts through its own
      provider. Re-enable it.

## Clean up (a day later)

- [ ] Check that no automation, script or dashboard still reads `sensor.infra_alerts`.
- [ ] Remove the `rest_command:` section, the `sensor.infra_alerts` trigger template from the
      `template:` section (keep `sensor.infra_alerts_keys`: the generators read it) and the
      recorder exclude for `sensor.infra_alerts`; delete `custom_templates/infra_alerts.jinja`.
      Reload template entities.
- [ ] Add the installed version to `HANDOFF-home-infra.md`.

## Rollback

In order; stop at the first that works.

1. Put the saved `packages/alert2/infra_alerts.yaml` back and reload Alert2 and template
   entities. The Alert2 ids are the same, so ack state carries over.
2. Reinstall the previous release through HACS, or remove the integration.
3. Last resort: roll VM 107 back to the snapshot. That returns *all* of HA to that moment.
