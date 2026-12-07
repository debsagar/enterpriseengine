# Contributing to EnterpriseEngine

Thanks for helping. This project builds a synthetic company that acts through real business applications. Contributions are welcome when they keep that company coherent, honest and traceable.

## Before you start

1. Read [SPEC.md](SPEC.md) (requirements **R1–R20**) and [DECISIONS.md](DECISIONS.md). Settled decisions are not reopened in PRs; propose a new decision in an issue instead.
2. Read [README.md](README.md) → [docs/HANDOFF.md](docs/HANDOFF.md) → [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Read [docs/PROVENANCE.md](docs/PROVENANCE.md) before making claims about the delivered dataset.
3. Employee behaviour (roles, triggers, decisions, messages) follows [docs/BEHAVIOUR.md](docs/BEHAVIOUR.md).

## PR workflow

1. Open or pick an issue that cites at least one requirement ID (e.g. `R3`).
2. Branch off `dev`: `git switch dev && git pull && git switch -c feat/<short-name>`.
3. Make a focused change. Extend the existing engine. Do not add a second simulation loop, substitute application tables, or canned single-transaction shortcuts.
4. Follow the **A–L change contract** ([docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)): name the blocks you touch, the evidence inputs, the resulting records and a meaningful check.
5. Run the offline checks:

   ```bash
   uv sync --locked --all-packages
   NORVALE_OFFLINE=1 uv run pytest contracts/ packages/engine/tests/
   uv run ruff check .
   uv run ruff format --check .
   uv run python scripts/check_versions.py
   python3 scripts/check_data.py
   ```

6. Open a PR to `dev`. Never push directly to `dev` or `main`, and never merge your own PR. The PR description must include:
   - requirement IDs cited;
   - affected A–L blocks and the changed behaviour;
   - the checks you **actually ran** and their results (not historical pass results);
   - remaining limits.

## Hard rules

- **Frozen data is evidence.** Never modify the delivered 120-day dataset, its hashes, or past failures and corrections. New behaviour belongs in a distinct run.
- **No secrets or private state.** Never commit credentials, raw SQL, mail archives, private traces/oracles, service volumes or `runs/`.
- **No unauthorized spend or live writes.** Do not run generation, make paid model calls, touch live services or publish unless your task explicitly authorizes it. Never silently approve when a model or API fails.
- **Role-scoped evidence.** What a simulated person sees stays separate from hidden simulator state (regimes, future schedules).
- **No overclaiming.** Do not describe ERP modules as separate MES/CRM applications, and do not claim benchmark quality or policy reuse the saved results do not show.
- **Keep it simple.** Reuse native product features and existing clients. Build company-agnostic components; no abstraction beyond what a component needs.
- **Versioning (R4).** Bump package versions when contracts change; `scripts/check_versions.py` must pass.

## Testing Standards (Avoiding Common AI Test Anti-Patterns)

Tests here protect business behaviour, not lines of code. Reviewers reject tests that fall into these patterns.

### 1. No tautological tests

Derive assertions from [SPEC.md](SPEC.md) requirements and business invariants, never by re-computing the implementation's own math.

- ❌ `assert result == price * qty * (1 - discount)` copied from the function under test.
- ✅ `assert branch_b_records.isdisjoint(branch_a_records)` because R3 says one branch's writes never appear in another.

Cite the requirement or invariant in the test name or docstring.

### 2. No reflexive over-mocking

Exercise the real `Engine`, real SQLite persistence including a save → restart → resume cycle, and disk-backed transport boundaries. Never mock the system under test.

- Mock only what offline tests cannot reach: live applications and paid model providers (SPEC §5 forbids live business-system calls in automated tests). Use `NORVALE_OFFLINE=1` and recorded fixtures.
- If a test still passes after you delete the code it claims to test, it is mocking too much.

### 3. No happy-path monoculture

Every behaviour change needs failure and boundary tests. Cover:

- **Authority rejections** (Block I): an unauthorized role's action is refused and no native record is written.
- **Missing permissions / visibility** (Block D): a role cannot observe evidence outside its scope.
- **Time cutoffs (`as_of`)**: evidence after the cutoff is invisible; evidence exactly at the boundary behaves as specified.
- **Pending work and explicit failure** (Block L): API errors and undecidable cases become recorded pending/failed work, never silent approval.
- **Fork isolation** (R3): writes after `Engine.fork()` in one branch never appear in the other or in the parent; pre-fork history is identical.

### 4. Check mutation and invariant strength

A test is only useful if breaking the business rule makes it fail. Before submitting, briefly mutate the rule (flip a comparison, skip the authority check, drop the readback) and confirm the test goes red. Mention the mutation you tried in the PR.

## Questions

Open an issue with the relevant requirement ID. For maintainer procedures, see [MAINTAINING.md](MAINTAINING.md).
