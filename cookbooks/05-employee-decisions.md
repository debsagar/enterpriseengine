# Employee decisions

Norvale's employees act through **contracts** in [`behaviour_roles.py`](../packages/environments/src/environments/norvale/native/behaviour_roles.py). A contract says what opens a case, what the employee may see, which actions exist and which record each action writes. The rules are in [BEHAVIOUR.md](../docs/BEHAVIOUR.md).

List who decides what:

```python
from environments.norvale.native.behaviour_roles import CONTRACTS

for c in CONTRACTS:
    print(f"{c['role']:10} {c['name']:15} {', '.join(c['actions'])}")
```

```text
PROC_ENG   design_change   raise_design_change, no_change
QA_MGR     nonconformance  close, keep_open, escalate
CFO        invoice         approve, hold, request_info
PLANNER    shortage        wait, reschedule, escalate
BUYER_CHEM invoice_answer  confirm, cannot_confirm
SC_MGR     shortage_answer await_delivery, chase_supplier, buy_now
PLANT_MGR  quality_answer  investigate_cause, accept_and_close
```

Try one employee's written rule on facts you make up. Nothing is started and nothing is written:

```python
from environments.norvale.native.behaviour_roles import BY_NAME

invoice = BY_NAME["invoice"]
evidence = {
    "invoice": {"supplier": "S", "grand_total": 200, "billed": {"OIL": 20}},
    "order": {"name": "PO-1", "supplier": "S", "grand_total": 200},
    "received": {"OIL": 10},
}
evidence["facts"] = invoice["facts"](evidence, "2027-01-10")
print([f["flag"] for f in evidence["facts"]["flags"]])
print(invoice["offline_rule"](evidence))
```

```text
['billed_over_received']
('hold', 'The invoice bills more than was ordered or received.')
```

**How a live decision is made**
1. A record opens a case, once.
2. Code gathers the evidence and computes flags. The employee's earlier decisions and replies are added.
3. JEV, a model that picks from a fixed list, says whether the case is routine. Routine cases follow the written rule.
4. Otherwise JEV picks the action (`NORVALE_DECISION_MODEL=jev`) or a language model does. JEV writes no text, so code words the reason.
5. Code holds an approval over a flag or a limit, then writes the record and reads it back.

**To add an employee decision:** write the trigger, evidence, facts, actions and rule; add one `contract(...)`; add a test that the rule does not approve when a blocking fact is present; run 14 free days.

**Mistakes to avoid**
- Evidence the employee's own account could not read.
- Trusting a record's `creation` date from QMS, MES or PLM. Their clock is the host's. Use the business day the record was first seen.
- A broad `except RuntimeError` around a model call. It can swallow the spending limit.
