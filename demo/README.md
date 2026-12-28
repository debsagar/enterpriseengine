# Demo tabs

Five self-contained views for a reader with zero context. All work offline: no services, credentials or paid model calls.

## How to open

- **HTML files:** open directly in a browser, e.g. `xdg-open demo/overview.html` (Linux) or `open demo/overview.html` (macOS), or double-click the file.
- **Notebooks:** read the pre-rendered `.html` export, or run them locally:

  ```bash
  uv sync --locked --all-packages
  uv run --with jupyterlab jupyter lab demo/engine_ontology_and_apis.ipynb
  ```

  `docs/notebooks/Behavior.ipynb` lists its own dependencies in [`docs/notebooks/requirements.txt`](../docs/notebooks/requirements.txt). Notebooks are read-only views of saved data.

## The five tabs

| # | Tab | What it proves |
|---|---|---|
| 1 | [`overview.html`](overview.html) | **Architecture & interactive A–L loop.** How the three packages fit together and how each decision flows from observation through the JEV router, rules or LLM judgment, validation, native writes and readback or explicit failure. |
| 2 | [`data-viewer.html`](data-viewer.html) | **120-day verified baseline + 8-app stack preview.** Browse the frozen Jan–Apr 2027 records from ERPNext, Gitea and email, and a separate days 1–13 preview of the in-progress 8-application stack. The preview is not a verified run. |
| 3 | [`../docs/notebooks/Behavior.ipynb`](../docs/notebooks/Behavior.ipynb) · [HTML](../docs/notebooks/Behavior.html) | **120-day business behavior.** Orders, production, purchasing, maintenance and decisions from the actual records, with explanations directly beneath each table. |
| 4 | [`engine_ontology_and_apis.ipynb`](engine_ontology_and_apis.ipynb) · [HTML](engine_ontology_and_apis.html) | **Engine ontology & 31 public API members.** What the engine owns versus components, a live `Engine.fork()` with identical pre-fork history and divergent outcomes, and the same engine driving more than one company (Norvale, Managed Services, `process.tank`). |
| 5 | [`harness-vision.html`](harness-vision.html) | **The end goal (target vision, not yet built).** Explains why we run on real business software instead of hand-made schemas, and the Input → Output pipeline for blindly extracting an enterprise ontology and temporal world model before real client data arrives. |

## What the demos do not claim

- No extraction benchmark score.
- The 8-app stack is a preview, not a verified trajectory.
- Separate MES and CRM applications are not yet part of the frozen run.

See the [main README](../README.md#maturity) for the full maturity table.
