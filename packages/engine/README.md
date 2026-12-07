# Engine

`from enterpriseengine import Engine` gives you the domain-agnostic discrete-event runtime. It dispatches events by business minute, priority, and insertion order, applying configured shifts and staffing. The injected consumer supplies the business behavior.

The run’s SQLite database preserves the clock, queued and in-flight work, history, consumer state, decisions, and write journal across restarts. `Engine.fork()` copies the committed database into a new run directory. When a run uses external stores, the caller supplies a snapshot hook and reopens the fork with transports bound to isolated copies of those stores.

| Public API family | Entry points |
| --- | --- |
| Catalog and scheduling | `extend()`, `catalog`, `schedule()`, `run()`, `available_start()` |
| Obligations and handoffs | `open_obligation()`, `handoff_obligation()`, `reassign_obligation()`, `resolve_obligation()` |
| Scoped evidence | `observe()`, `observe_world()` |
| Native writes and readback | `write()`, `confirm()` |
| Decisions and diagnostics | `call_provider()`, `save_consumer_decision()`, `load_consumer_decision()`, `trace()`, `metrics()` |
| Component state and branching | `register_component_state()`, `commit_component_state()`, `fork()` |
| Exports and extraction | `export()`, `extractor_questions()`, `private_truth()` (internal grading evidence) |

Run the engine tests from the repository root.

```bash
NORVALE_OFFLINE=1 uv run python -m pytest packages/engine/tests/
```

See the [runtime guide](src/engine/README.md) and [engine architecture](../../docs/ENGINE-ARCHITECTURE.md) for API contracts and recovery behavior.
