# Cookbooks

Short, working recipes for the engine, its parts and Norvale. People can follow them, and coding agents can load the one that matches the task instead of reading the source.

Every Python block runs as written and prints the text under it. `python cookbooks/check.py` runs them all and fails if one is out of date; CI runs it too. Shell blocks that start Docker or spend money are marked and are not run.

| You want to | Recipe | Needs |
| --- | --- | --- |
| Make people do timed work, and survive a crash | [01 First company](01-first-company.md) | Python |
| Try a change without touching the original | [02 What if](02-what-if.md) | Python |
| Give someone a duty with a deadline | [03 Duties](03-duties.md) | Python |
| Break a machine on purpose | [04 Break a tank](04-break-a-tank.md) | Python |
| Add or change what an employee decides | [05 Employee decisions](05-employee-decisions.md) | Python |
| Start, watch, stop and resume Norvale | [06 Run Norvale](06-run-norvale.md) | Docker, 16 GB memory |
| Read the records as they stood on a day | [07 Read the records](07-read-the-records.md) | Python 3.11 |
| Score an extractor against the answer key | [08 Grade an extractor](08-grade-an-extractor.md) | Python 3.11 |

Set up once: `uv sync --locked --all-packages`, then `uv run python your_file.py`.

## Rules to know first

- **Time is whole minutes.** Minute 0 is midnight on day 0, so 540 is 09:00.
- **Work commits when its event completes.** If a handler raises, its state changes are dropped and the event waits to run again.
- **Two worlds.** `observable/` is what an employee or extractor may see. `private/` and `business/` hold the answer key, hidden causes and passwords. Never give them to an extractor.
- **Paid means paid.** Norvale without `--offline` calls models. It refuses to start without a spending limit and stops when the limit is reached.
- **A run directory is one run.** Never reuse one, and never edit a finished one.
