# Run Norvale

See the plan. This starts nothing and spends nothing:

```bash
uv run norvale-simulate --scenario packages/environments/src/environments/norvale/scenarios/norvale-180d.json --run ../norvale-180 --plan
```

Build the images and get the clock library once, from [this section](../docs/GENERATING.md#prepare-images-and-the-shared-clock). Then choose one:

Free, fixed rules:

```bash not-run
export NORVALE_CLOCK_LIB=$PWD/env-cache/lib NORVALE_BEHAVIOUR_ROLES=1
uv run norvale-simulate --scenario SCENARIO.json --run ../norvale-run --offline
```

**Paid**, JEV deciding and a small model wording messages, stopping at one dollar:

```bash not-run
export NORVALE_CLOCK_LIB=$PWD/env-cache/lib NORVALE_BEHAVIOUR_ROLES=1
export TYPESAFE_API_KEY=... OPENROUTER_API_KEY=...
export NORVALE_DECISION_MODEL=jev NORVALE_COMMS_MODEL=openai/gpt-4.1-nano
export NORVALE_SPEND_CEILING_USD=1 NORVALE_JEV_USD_PER_MTOK=0.042
uv run norvale-simulate --scenario SCENARIO.json --run ../norvale-run
```

Start a long run detached (`setsid nohup ... &`). `NORVALE_BEHAVIOUR_ROLES` is read once, when the run is made.

| You want to | Do |
| --- | --- |
| See where it is | read `business/heartbeat.json`: day, spend, errors today, and `stopped` with the reason |
| See whether employees behave | read `run_targets` in `business/behaviour.json` |
| Resume after any stop | run the same command again. Finished stages are not repeated |
| Resume after the spending limit | raise `NORVALE_SPEND_CEILING_USD`, then the same command. It is the total for the run |
| Stop its containers | `uv run norvale-simulate --run ../norvale-run --services stop`. Never `down -v`: that deletes the records |

**What to expect.** Commissioning takes about 10 minutes. A 14-day free run took 80 to 105 minutes on 4 cores and 16 GB, and later days were slower than early ones. One Norvale at a time fits in 16 GB.

**Before trusting a long run**, check day 14: every chain in `verification.json`, every role in `run_targets`, and no growing list in `past_due`.
