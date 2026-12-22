# Contracts

Cross-package tests exercise the engine, component registry, company consumers, and application transport contracts together. Coverage includes end-to-end record checks, dated changes, restart and fork isolation, and failure recovery.

Run the suite from the repository root.

```bash
NORVALE_OFFLINE=1 uv run python -m pytest contracts/
```

Test through the public entry point and assert on observable results, such as confirmed records and their links. Avoid assertions that merely restate fixture inputs and mocks that replace the behavior under test. Exercise failure paths and verify that forks isolate writes and retries avoid duplicate records. See [Contributing](../CONTRIBUTING.md).
