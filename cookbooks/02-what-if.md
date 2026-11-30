# What if

Copy a run at a saved moment, change the copy, and compare. The original does not move.

```python
from time import monotonic

from enterpriseengine import Engine


class Shop:
    config = {}

    def handle(self, run, kind, payload):
        run.state["stock"] = run.state.get("stock", 100) + (payload["qty"] if kind == "deliver" else -payload["qty"])


def open_run(path):
    return Engine(path, Shop(), seed=1, native=None, providers=None, monotonic=monotonic)


run = open_run("shop")
run.schedule("sale-1", "sell", 60, payload={"qty": 70})
run.run(until=100, advance=True)

branch = open_run(run.fork("shop-late-delivery"))
run.schedule("truck", "deliver", 120, payload={"qty": 50})
for each in (run, branch):
    each.schedule("sale-2", "sell", 180, payload={"qty": 40})
    each.run(until=200)
print("truck came:", run.state["stock"])
print("truck never came:", branch.state["stock"])
```

```text
truck came: 40
truck never came: -10
```

**Mistakes to avoid**
- Forking inside a handler. Fork between `run.run(...)` calls.
- Forking a run attached to outside software without `snapshot_external`. The engine refuses, because both copies would write to the same software. **Norvale with live applications therefore cannot be forked today**; its offline tank can.
