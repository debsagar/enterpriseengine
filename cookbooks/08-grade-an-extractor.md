# Grade an extractor

An extractor reads `RUN/observable` and answers with facts. The answer key was written from the simulator's private state, not from those records.

```python
from environments.norvale.native.reference import score

key = [
    dict(relation="pays", subject="Payment Entry/P1", object="Sales Invoice/I1", date="2027-01-05",
         observable=True, observable_from="2027-01-05"),
    dict(relation="pays", subject="Payment Entry/P2", object="Sales Invoice/I2", date="2027-01-20",
         observable=True, observable_from="2027-01-20"),
    dict(relation="delivers", subject="Delivery Note/D1", object="Sales Order/S1", date="2027-01-04",
         observable=True, observable_from="2027-01-04"),
]
answers = [dict(relation="pays", subject="Payment Entry/P1", object="Sales Invoice/I1")]
print(score(key, answers, until="2027-01-10")["mean_f1"])
peeked = answers + [dict(relation="pays", subject="Payment Entry/P2", object="Sales Invoice/I2")]
print(score(key, peeked, until="2027-01-10")["relations"]["pays"]["precision"])
```

```text
0.5
0.5
```

The first score is 0.5 because payments are right and deliveries are missing. The second extractor knew a payment ten days early, so half of its payments are wrong.

On a real run:

```bash not-run
uv run python -m environments.norvale.native.reference build RUN          # once, after the run
uv run python cookbooks/records_only.py RUN/observable 2027-03-01 > answers.jsonl
uv run python -m environments.norvale.native.reference score RUN answers.jsonl --until 2027-03-01
```

| Tier | Example | Found by |
| --- | --- | --- |
| Links | which payment settles which invoice | reading one record |
| Several steps | which order did this drum of oil end up in? which failed test held an order up? | joining applications |
| Hidden | on which days was demand above normal? | inference only; scored apart |

**How good is the key?** On the 14-day run, `records_only.py` rebuilt all 684 record facts, none missing and none extra, without opening the private folder. Two sources agreeing is evidence that the key is right. It also means that **links alone are an easy test** for code written by someone who knows the schema. Compare extractors that were not told it, and look at the several-step and hidden tiers.

**What it does not grade**
- Free text: whether a message was understood.
- What would have happened otherwise. Live Norvale cannot be forked, so there is no counterfactual key.
- Runs made before end-of-day states were saved have no dates, so `--until` is refused on them.
- An answer is right only if names match. Use `Entity/native ID`, as in the archive.
