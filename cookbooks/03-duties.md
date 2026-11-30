# Duties

A duty (the code calls it an obligation) has an owner, a deadline and the records it rests on. It can change hands, and it closes only with evidence.

```python
from time import monotonic

from enterpriseengine import Engine


class Office:
    config = {}

    def handle(self, run, kind, payload):
        if kind == "complaint":
            run.state["duty"] = run.open_obligation("complaint-7", owner="clerk", due=600, evidence=[])
        elif kind == "handover":
            run.handoff_obligation(run.state["duty"], owner="manager", due=700)
        else:
            run.state.setdefault("seen", []).append([run.now, len(run.obligations()), kind])


run = Engine("office", Office(), seed=1, native=None, providers=None, monotonic=monotonic)
shift = {"shifts": [[0, 1440]], "staff": 1}
run.extend("people", roles={"clerk": shift, "manager": shift})
run.schedule("c", "complaint", 540, payload={}, role="clerk")
run.schedule("h", "handover", 570, payload={}, role="clerk")
run.schedule("l1", "clerk looks", 580, payload={}, role="clerk")
run.schedule("l2", "manager looks", 580, payload={}, role="manager")
run.run(until=600)
print(run.state["seen"])
```

```text
[[580, 0, 'clerk looks'], [580, 1, 'manager looks']]
```

The duty left the clerk's list and joined the manager's. Each person sees only their own duties, and only from inside their own work, so `run.obligations()` in a plain script is refused.

To close one, call `run.resolve_obligation(id, evidence={"system": ..., "native_id": ...})`. The record must be one that person can see and that outside software confirmed.
