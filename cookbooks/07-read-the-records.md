# Read the records

The collector copies what each application shows into one archive, the lake. Each row is one version of one record, with the business day from which it counts. This builds a tiny one and reads it as of two days:

```python
import json

from environments.norvale.integrations.lake.adapter import Lake
from environments.norvale.integrations.lake.adapter import observation
from environments.norvale.integrations.lake.manifest import state_at

lake = Lake("tiny-lake", {"reader": ["Sales Order"]})
for day, status in (("2027-01-02", "To Deliver"), ("2027-01-05", "Completed")):
    observation.set((day, False))
    lake.ingest("erp", "Sales Order", [{"name": "SO-1", "status": status}])

rows = lake.read("reader", "Sales Order")
for day in ("2027-01-03", "2027-01-06"):
    (row,) = state_at(rows, day)
    print(day, json.loads(row["payload"])["status"])
```

```text
2027-01-03 To Deliver
2027-01-06 Completed
```

For a real run, open `RUN/observable/lake/delta` the same way. `RUN/observable/days/<date>/manifest.json` lists the exact version of every record on that date.

**Mistakes to avoid**
- Taking the newest row and calling it the past. Always go through `state_at`.
- Joining two applications on number alone. `35` is a production order in the MES and something else elsewhere; a record is its source, entity and ID.
