"""A baseline extractor: rebuild the links from the archive alone. python cookbooks/records_only.py RUN/observable [UNTIL]

It never opens the private folder. Scoring its answers checks the answer key as much as the extractor: both were made
from different sources, so where they disagree one of them is wrong.
"""

import json
import sys
from pathlib import Path

from environments.norvale.integrations.lake.adapter import Lake
from environments.norvale.integrations.lake.manifest import row_day


def extract(observable, until="9999"):
    lake, out = Lake(Path(observable) / "lake/delta", {}), set()

    def latest(entity):
        rows = [r for r in lake._rows(entity=entity) if (row_day(r) or "9999") <= until]
        docs = {}
        for row in sorted(rows, key=lambda r: r["ingested_at"]):
            docs[row["native_id"]] = json.loads(row["payload"])
        return docs

    def add(relation, subject, obj):
        out.add((relation, subject, obj))

    for name, doc in latest("Delivery Note").items():
        if doc["docstatus"] == 1:
            for row in doc["items"]:
                add("delivers", f"Delivery Note/{name}", f"Sales Order/{row['against_sales_order']}")
            for row in doc.get("quality_releases") or doc["items"]:
                add("shipped_in", "Batch/" + (row.get("batch") or row["batch_no"]), f"Delivery Note/{name}")
    for name, doc in latest("Sales Invoice").items():
        for row in doc["items"]:
            add("bills_delivery", f"Sales Invoice/{name}", f"Delivery Note/{row['delivery_note']}")
    for name, doc in latest("Purchase Receipt").items():
        for row in doc["items"]:
            add("receives", f"Purchase Receipt/{name}", f"Purchase Order/{row['purchase_order']}")
            add("received_in", f"Batch/{row['batch_no']}", f"Purchase Receipt/{name}")
            add("ordered_from", f"Batch/{row['batch_no']}", f"Purchase Order/{row['purchase_order']}")
    for name, doc in latest("Purchase Invoice").items():
        for row in doc["items"]:
            add("bills_order", f"Purchase Invoice/{name}", f"Purchase Order/{row['purchase_order']}")
    for name, doc in latest("Payment Entry").items():
        for row in doc["references"]:
            add("pays", f"Payment Entry/{name}", f"{row['reference_doctype']}/{row['reference_name']}")
    orders = {  # a replacement order names its sales order in the definition it was released with
        name: doc.get("sales_order") or (doc.get("definition") or {}).get("replenishes_sales_order")
        for name, doc in latest("Work Order").items()
    }
    work_of = {}
    outputs = {}
    for doc in latest("Stock Entry").values():
        if doc.get("completion_id"):
            for row in doc["items"]:
                if row.get("is_finished_item"):
                    outputs[doc["completion_id"].rsplit(":", 1)[1]] = row["batch_no"]
    used = {}
    for name, doc in latest("mrp.production").items():
        if not doc["erp_work_ref"].startswith("MFG-WO"):
            continue  # a rework order
        add("executed_as", f"Work Order/{doc['erp_work_ref']}", f"mrp.production/{name}")
        if order := orders.get(doc["erp_work_ref"]):
            add("made_for", f"Work Order/{doc['erp_work_ref']}", f"Sales Order/{order}")
        if name in outputs:
            work_of[outputs[name]] = doc["erp_work_ref"]
            add("produced", f"mrp.production/{name}", f"Batch/{outputs[name]}")
        for row in doc["inputs"]:
            add("consumed", f"mrp.production/{name}", f"Batch/{row['lot_name']}")
            if name in outputs:
                used.setdefault(row["lot_name"], set()).add(outputs[name])
    for doc in latest("Norvale QMS Disposition").values():
        batch = doc.get("output_batch") or doc["batch_no"]
        add("released_by", f"Batch/{batch}", f"Quality Inspection/{doc['inspection']}")
        if doc.get("output_batch") and doc["output_batch"] != doc["batch_no"]:
            add("reworked_into", f"Batch/{doc['batch_no']}", f"Batch/{batch}")
            used.setdefault(doc["batch_no"], set()).add(batch)
    for name, doc in latest("Quality Inspection").items():
        if order := doc.get("workflow_state") != "Lot Released" and orders.get(work_of.get(doc["batch_no"])):
            if any(r.get("status") == "Rejected" for r in doc["readings"]):
                add("held_up_by", f"Sales Order/{order}", f"Quality Inspection/{name}")
        if doc.get("workflow_state") == "Lot Rejected":
            add("rejected_by", f"Batch/{doc['batch_no']}", f"Quality Inspection/{name}")
    for doc in latest("Mail Message").values():
        if "Decision on " in doc["subject"]:
            record, action = doc["subject"].split("Decision on ", 1)[1].rsplit(": ", 1)
            kind = "Purchase Order" if record.startswith("PUR-ORD") else "ToDo"
            record = record.removeprefix("reorder request ")
            add("decided", f"{kind}/{record}", "SCM_MGR:" + action.replace(" ", "_"))
    to_order = {}
    delivery = {s: o for r, s, o in out if r == "delivers"}
    for relation, batch, note in list(out):
        if relation == "shipped_in" and note in delivery:
            to_order.setdefault(batch.removeprefix("Batch/"), set()).add(delivery[note])
    for first in used:
        seen, todo = {first}, list(used[first])
        while todo:
            batch = todo.pop()
            if batch in seen:
                continue
            seen.add(batch)
            for order in to_order.get(batch, ()):
                add("lot_in_order", f"Batch/{first}", order)
            todo += used.get(batch, ())
    return sorted(out)


if __name__ == "__main__":
    for relation, subject, obj in extract(*sys.argv[1:3]):
        print(json.dumps(dict(relation=relation, subject=subject, object=obj)))
