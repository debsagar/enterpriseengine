# First company

One analyst starts at 09:00. Two samples wait. The power fails during the second, and the run picks up where it stopped.

```python
from time import monotonic

from enterpriseengine import Engine


class Lab:
    config = {}

    def __init__(self, power=True):
        self.power = power

    def handle(self, run, kind, payload):
        if payload["sample"] == "B" and not self.power:
            raise RuntimeError("power cut")
        run.state.setdefault("done", []).append([payload["sample"], run.event_started_at, run.now])


def open_run(power=True):
    return Engine("lab-run", Lab(power), seed=1, native=None, providers=None, monotonic=monotonic)


run = open_run(power=False)
run.extend(
    "opening",
    roles={"analyst": {"shifts": [[540, 1020]], "staff": 1}},
    events=[
        {"id": s, "kind": "test", "at": 525, "duration": 10, "role": "analyst", "payload": {"sample": s}} for s in "AB"
    ],
)
try:
    run.run(until=600)
except RuntimeError as error:
    print(error, run.state["done"])

run = open_run()
run.run(until=600)
print("resumed", run.state["done"])
```

```text
power cut [['A', 540, 550]]
resumed [['A', 540, 550], ['B', 550, 560]]
```

**Why it works**
- Both samples ask for 08:45. The shift opens at 09:00, so A starts at 540. There is one analyst, so B waits until 550.
- `handle` runs when the work finishes: `run.event_started_at` is the start and `run.now` the end.
- A finished and was saved. B raised, so nothing of it was saved, and the reopened run does it once.

**Mistakes to avoid**
- Keeping state on your own object. Only `run.state` is saved.
- Using the clock or `random` in a handler. Use `run.now` and the seed, or a repeat will differ.
- Two events with one `id`: the second is refused.
