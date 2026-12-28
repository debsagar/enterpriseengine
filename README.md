# EnterpriseEngine

**Start here** · [Current handoff](docs/HANDOFF.md) · [Project history](docs/HISTORY.md) · [Norvale reference ontology](ontology/README.md) · [Operating loop](docs/ARCHITECTURE.md)

EnterpriseEngine simulates a company that does its work through **real, separately stored business applications**. Simulated employees observe only what their role can see, decide (by rule or, for consequential cases, by an LLM), and write native records into tools such as ERPNext, Gitea and email. Offline runs with snapshot support can branch at the current committed minute. Live Norvale applications cannot yet be copied into a branch.

The goal ([SPEC.md](SPEC.md)) is records realistic enough to answer what-if questions and to look like a real client's databases, as input for our downstream extraction and world-model harness, **[EnterpriseHarness](https://github.com/debsagar/enterpriseharness)**.

### Why EnterpriseEngine + Norvale Exist (State Clock vs. Event Clock)
Enterprise software stores the **State Clock** (flat current snapshots). Real operational decisions depend on the **Event Clock** (what happened, in what order, and why across separate systems—ERP, MES, QMS, PLM, email, chat, tickets). Public benchmarks like CRMArena-Pro or Spider 2.0 test static State-Clock queries, and static historical logs like BPI 2019 only show the single path that occurred. **Norvale on EnterpriseEngine** provides a multi-app, role-scoped company with a traceable ground-truth Event Clock (`private/` vs. `observable/`) and separate offline branching support, enabling **[EnterpriseHarness](https://github.com/debsagar/enterpriseharness)** to be evaluated on prospective decision-time tasks (`cutoff_date < target_event_date`) without leaking future state.

> [!IMPORTANT]
> This project is honest about its maturity. A 120-day trajectory is verified and frozen. The engine is reusable across companies. The 8-application stack and the extraction harness are **in progress**, and **no benchmark score is claimed**. See [Maturity](#maturity).

---

## Historical demos

Open these offline in a browser or Jupyter. No services, credentials or paid calls are needed. Details: [demo/README.md](demo/README.md).

| # | Tab | What it shows |
|---|---|---|
| 1 | [`demo/overview.html`](demo/overview.html) | Architecture and an interactive walk through the A–L operating loop |
| 2 | [`demo/data-viewer.html`](demo/data-viewer.html) | The verified 120-day baseline, plus a preview of the latest 8-app stack (days 1–13) |
| 3 | [`docs/notebooks/Behavior.ipynb`](docs/notebooks/Behavior.ipynb) · [HTML](docs/notebooks/Behavior.html) | 120-day business behavior, read-only, explained below each table |
| 4 | [`demo/engine_ontology_and_apis.ipynb`](demo/engine_ontology_and_apis.ipynb) · [HTML](demo/engine_ontology_and_apis.html) | Engine ontology, the 31 public API members, an offline fork, and multi-company proof |

---

## Architecture: three packages

```mermaid
flowchart LR
    E["packages/engine (0.3.0)<br/>clock, event queue, SQLite save/resume,<br/>Engine.fork(), role-scoped visibility"]
    C["packages/components (0.1.0)<br/>entity types and behaviour<br/>e.g. process.tank, ERP/QMS clients"]
    V["packages/environments (0.1.0)<br/>company assemblies:<br/>Norvale, Managed Services"]
    A["Real applications<br/>(ERPNext, Gitea, Email, ...)"]
    R["Observable records<br/>(native exports, crosslinks)"]
    X["Extraction harness<br/>(in progress)"]

    C -->|"registers with"| E
    V -->|"assembles"| C
    V -->|"runs on"| E
    V -->|"native API writes + readback"| A
    A --> R --> X
```

| Package | Owns | Never owns |
|---|---|---|
| [`packages/engine`](packages/engine/README.md) | Time, event ordering, dispatch, save/resume, branching, who-can-see-what as of a time, confirmed writes, model-call recording | Any entity type (roles, products, equipment, policies) |
| [`packages/components`](packages/components/README.md) | Every entity type and its behaviour, settings, connectors, provenance | Any one company's specifics |
| [`packages/environments`](packages/environments/README.md) | One company assembled from components: sites, people, authority, software, starting state | Its own copy of component logic |

The engine imports no component or environment code (an invariant checked by `scripts/check_imports.py`).

---

## The A–L operating loop

Every behavior change maps onto this loop. Full code map: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

```mermaid
flowchart TD
    A["A. Company setup<br/>(identities, permissions, stock, policies)"] --> B["B. Advance one clock<br/>(save and resume)"]
    B --> C["C. World conditions and physical consequences"]
    C --> D["D. Scoped observation<br/>(only what the role can see)"]
    D --> E["E. Prior decisions and effective policies"]
    E --> F{"F. JEV router"}
    F -->|"routine / known"| G["G. Rules / authorized policy (code)"]
    F -->|"judgment required"| H["H. Role LLM judgment"]
    F -->|"cannot decide"| L["L. Pending work / explicit failure"]
    G --> I["I. Validate authority and constraints"]
    H --> I
    I -->|"rejected"| L
    I -->|"allowed"| J["J. Native application writes"]
    J --> K["K. Readback, evidence, export"]
    J -->|"API error"| L
    K --> B
    L --> B
```

Code handles routine work; LLMs judge only consequential cases; failures are never silently approved.

---

## Counterfactual branching with `Engine.fork()`

`Engine.fork()` copies engine state and every registered component's state into an independent branch (R3). Both branches share identical history up to the fork; after it, only the injected business policy differs, and the parent run is untouched.

```mermaid
flowchart LR
    P["Parent run<br/>minute 0 to fork minute"] --> F["Engine.fork() at minute t"]
    P -.->|"unchanged after fork"| PU["Parent continues as recorded"]
    F --> A["Branch A: policy 'pause and check'"]
    F --> B["Branch B: policy 'continue'"]
    A --> AO["Minute-by-minute outcomes A<br/>(lot quality, release, stock, order)"]
    B --> BO["Minute-by-minute outcomes B<br/>(lot quality, hold, shortfall, order)"]
```

The fork is generic: it knows nothing about tanks or factories. Examples of what plugs into it:

- **`process.tank`** — one pluggable process component (the heated tank TK-101 from the SPEC's first question), advanced in scans and emitting boundary events onto the engine queue.
- **Norvale** — the first company: manufacturing, sales, maintenance and tickets.
- **Managed Services** — a second consumer with service obligations, proving the engine is not Norvale-specific (R11).

These consumers live in [`packages/environments/src/environments/consumers`](packages/environments/src/environments/consumers). Tab 4 runs an offline fork and the multi-company check.

## Install and use from Python

```python
from time import monotonic
from enterpriseengine import Engine


class QualityDesk:
    config = {}

    def handle(self, run, kind, payload):
        if kind != "inspect":
            raise ValueError(kind)
        result = "in range" if 5.0 <= payload["ph"] <= 6.0 else "out of range"
        run.state.setdefault("inspections", {})[payload["lot"]] = [run.now, result]


company = Engine("quality-run", QualityDesk(), seed=42, native=None, providers=None, monotonic=monotonic)
company.extend(
    "opening-v1",
    roles={"analyst": {"shifts": [[540, 1020]], "staff": 1}},
    events=[
        {"id": "sample-A", "kind": "inspect", "at": 525, "duration": 10, "role": "analyst", "payload": {"lot": "A", "ph": 7.2}},
        {"id": "sample-B", "kind": "inspect", "at": 525, "duration": 10, "role": "analyst", "payload": {"lot": "B", "ph": 5.5}},
    ],
)
company.run(until=600)
print(company.state["inspections"])
```

---

## Maturity

| Area | Status | Evidence |
|---|---|---|
| **120-day baseline** (ERPNext, Gitea, Email) | ✅ Verified and frozen. Jan 1–Apr 30 2027: 258 orders, 328 production jobs, 15 maintenance jobs, 3,821 native documents; 70 JEV calls and 105 model decisions. Nine saved live checks passed. | [data/summary.json](data/summary.json), [data/checks.json](data/checks.json), [docs/PROVENANCE.md](docs/PROVENANCE.md) |
| **Reusable multi-company engine** | ✅ One engine (0.3.0) runs Norvale and Managed Services; fork and save/resume covered by offline tests. | [contracts/](contracts/README.md), [packages/engine/tests](packages/engine/tests) |
| **8-app stack** | 🚧 In progress — the demo shows days 1–13. See the handoff for the later 73-day run. | Tab 2 |
| **Extraction harness / benchmark** | 🚧 In progress — **no benchmark score is claimed.** | [docs/HANDOFF.md](docs/HANDOFF.md) |

Known limits of the frozen run: no standing-policy executions occurred; QA passes are nominal; payroll is aggregate; scheduling is modeled daily/shift; policy and role evolution are incomplete; Gitea uses real server timestamps (simulated dates appear in text). Separate MES and CRM applications do not exist yet. ERP modules are not a substitute for them.

---

## Setup and offline verification

Requires Python 3.10+ and [`uv`](https://docs.astral.sh/uv/). None of these commands need Docker, credentials or paid model calls.

```bash
uv sync --locked --all-packages                               # install the workspace
NORVALE_OFFLINE=1 uv run pytest contracts/ packages/engine/tests/   # contract + engine tests
uv run ruff check .                                           # lint
uv run ruff format --check .                                  # formatting
uv run python scripts/check_versions.py                       # package version locks (R4)
python3 scripts/check_data.py                                 # frozen dataset integrity
```

`NORVALE_OFFLINE=1` disables paid model calls and routes decisions through deterministic rules. Generating a new run against live services is documented in [docs/GENERATING.md](docs/GENERATING.md) and must never overwrite the frozen dataset.

---

## Repository map

| Path | Purpose |
|---|---|
| [packages/engine/README.md](packages/engine/README.md) | Domain-agnostic engine |
| [packages/components/README.md](packages/components/README.md) | Reusable component library |
| [packages/environments/README.md](packages/environments/README.md) | Company assemblies (Norvale, Managed Services) |
| [contracts/README.md](contracts/README.md) | Cross-package offline contract tests |
| [docs/README.md](docs/README.md) | Architecture, behaviour, provenance, generation guides |
| [demo/README.md](demo/README.md) | The four zero-context demo tabs |
| [scripts/README.md](scripts/README.md) | Checks, generation and viewer builders |
| [data/README.md](data/README.md) | Frozen 120-day observable dataset |

Key documents: [SPEC.md](SPEC.md) (requirements R1–R20) · [DECISIONS.md](DECISIONS.md) · [docs/HANDOFF.md](docs/HANDOFF.md) · [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/BEHAVIOUR.md](docs/BEHAVIOUR.md) · [MAINTAINING.md](MAINTAINING.md) · [CONTRIBUTING.md](CONTRIBUTING.md)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Every PR targets `dev` and cites at least one requirement ID from [SPEC.md](SPEC.md).
