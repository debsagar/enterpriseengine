"""Build and use the answer key of a finished Norvale run.

    python -m environments.norvale.native.reference build RUN
    python -m environments.norvale.native.reference score RUN ANSWERS.jsonl --until 2027-03-01

An answer is one JSON line: {"relation", "subject", "object", "date"}. Subjects and objects are native record names,
such as "Sales Order/SAL-ORD-2027-00001". The key comes from the simulator's private state, never from the records
given to the extractor. Facts naming a record the archive does not hold are kept but not scored.
The key is private: give an extractor only RUN/observable and the RELATIONS below.
"""

import argparse
import gzip
import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from environments.norvale.integrations.lake.adapter import Lake
from environments.norvale.integrations.lake.manifest import RUN_START
from environments.norvale.paths import RUN_ARCHIVE

RELATIONS = {
    "delivers": "Delivery Note -> the Sales Order it ships against",
    "bills_delivery": "Sales Invoice -> Delivery Note",
    "pays": "Payment Entry -> the Sales or Purchase Invoice it settles",
    "receives": "Purchase Receipt -> Purchase Order",
    "bills_order": "Purchase Invoice -> Purchase Order",
    "made_for": "Work Order -> the Sales Order it was made for",
    "executed_as": "Work Order -> the manufacturing execution in the MES (mrp.production)",
    "produced": "manufacturing execution -> the Batch it produced",
    "consumed": "manufacturing execution -> a Batch it used",
    "shipped_in": "Batch -> Delivery Note",
    "received_in": "Batch -> Purchase Receipt",
    "reworked_into": "failed Batch -> the Batch that came out of rework",
    "released_by": "Batch -> the Quality Inspection that released it",
    "rejected_by": "Batch -> the Quality Inspection that rejected it",
    "ordered_from": "Batch -> Purchase Order",
    "decided": "reviewed record -> 'ROLE:action'",
}
# No single record answers these.
MULTI_HOP = {
    "lot_in_order": "input Batch -> Sales Order it ended up in, through production, rework and delivery",
    "held_up_by": "Sales Order -> the failed Quality Inspection on a lot made for it",
}
# No record states these; they must be inferred from their effects. Scored apart, never in the headline.
HIDDEN = {"under_pressure": "'demand', 'supply' or 'cost' -> a business date on which it ran above normal"}


def final_state(run):
    path = run / "business/scheduled-additions/engine.sqlite3"
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        data = json.loads(db.execute("SELECT data FROM checkpoint").fetchone()[0])
    return data["state"]["norvale_company"]


def daily_states(run):
    """(date, state) for each saved end of day, oldest first; only the final state for runs that saved none."""
    for path in sorted((run / "business/private/truth").glob("*.json.gz")):
        with gzip.open(path, "rt") as saved:
            row = json.load(saved)
        yield row["date"], row["state"]


def facts_of(state):
    """Every (relation, subject, object) true in one state."""
    out, docs, flow, ops = set(), state["docs"], state["company_erp"], state["ops"]

    def ref(key):
        row = docs.get(key)
        return row and f"{row['doctype']}/{row['name']}"

    def add(relation, subject, obj):
        if subject and obj:
            out.add((relation, subject, obj))

    lots, works, ran = flow["lots"], flow["work"], {}
    for lot in lots.values():
        batch = "Batch/" + lot["batch"]
        if lot["kind"] == "incoming":
            add("received_in", batch, "Purchase Receipt/" + lot["source_id"])
            add("ordered_from", batch, "Purchase Order/" + lot["purchase_order"])
    by_execution = {lot["completion_id"]: lot["batch"] for lot in lots.values() if lot.get("completion_id")}
    for done in flow["completions"].values():
        if not done.get("done"):
            continue
        report = done["report"]
        execution = "mrp.production/" + report["id"].rsplit(":", 1)[1]
        work = works[done["work"]]
        add("executed_as", ref(done["work"]), execution)
        add("made_for", ref(done["work"]), ref(work["order"]))
        output = by_execution.get(report["id"])
        add("produced", execution, output and "Batch/" + output)
        for row in report["inputs"]:
            add("consumed", execution, "Batch/" + row["batch"])
            if output:
                ran.setdefault(row["batch"], set()).add(output)
    for row in flow["rework"].values():
        if row.get("output_batch"):
            add("reworked_into", "Batch/" + row["request"]["batch"], "Batch/" + row["output_batch"])
            ran.setdefault(row["request"]["batch"], set()).add(row["output_batch"])
    failed = {b: (f["id"] if type(f) is dict else f) for b, f in state.get("operating_lot_rejections", {}).items()}
    failed |= {
        r["request"]["batch"]: r["authority"]["inspection"] for r in flow["rework"].values() if r.get("authority")
    }
    made = {lot["batch"]: lot["work_order"] for lot in lots.values() if lot.get("work_order")}
    orders = {docs[key]["name"]: ref(work["order"]) for key, work in works.items() if key in docs}
    for batch, inspection in failed.items():
        add("held_up_by", orders.get(made.get(batch)), "Quality Inspection/" + inspection)
    ships = {}
    for key, row in flow["shipments"].items():
        if row.get("departed_day") is None:
            continue
        add("delivers", ref(key), "Sales Order/" + row["sales_order"])
        for line in row["rows"]:
            add("shipped_in", "Batch/" + line["batch"], ref(key))
            ships.setdefault(line["batch"], set()).add("Sales Order/" + row["sales_order"])
    for first in lots:
        seen, todo = set(), [first]
        while todo:
            batch = todo.pop()
            if batch in seen:
                continue
            seen.add(batch)
            todo += ran.get(batch, ())
            if batch != first:
                for order in ships.get(batch, ()):
                    add("lot_in_order", "Batch/" + first, order)
    for batch, disposition in flow["synced"].items():
        if disposition and disposition.get("status") == "released" and disposition.get("evidence"):
            add("released_by", "Batch/" + batch, "Quality Inspection/" + disposition["evidence"])
    for batch, found in state.get("operating_lot_rejections", {}).items():
        add("rejected_by", "Batch/" + batch, "Quality Inspection/" + (found["id"] if type(found) is dict else found))
    for key in ops["purchases"]:
        add("receives", ref("receipt:" + key), ref(key))
        add("bills_order", ref("invoice:" + key), ref(key))
    for key, row in ops["invoices"].items():
        if (docs.get(key) or {}).get("doctype") == "Sales Invoice":
            add("bills_delivery", ref(key), ref(key.removeprefix("invoice:")))
        for payment in row.get("payments", ()):
            add("pays", "Payment Entry/" + payment, ref(key))
    cases = state.get("role_cases", {})
    for key, row in state["decisions"].items():
        if row["mode"] in ("provider-unavailable", "pending-policy"):
            continue
        case = cases.get(key.removeprefix("case:"))
        # reviews are keyed "<kind>:<plan key>:<day>", and a plan key names its native document
        subject = f"{case['type']}/{case['record']}" if case else ref(key.split(":", 1)[-1].rsplit(":", 1)[0])
        action = case["action"] if case and case.get("action") else row["output"]["action"]
        add("decided", subject, f"{row['input']['role']}:{action}")
    return out


def build(run):
    """Write <run>/private/reference/{facts.jsonl,hidden.jsonl,report.json}."""
    run = Path(run)
    first, gone = {}, {}
    for day, state in daily_states(run):
        now = facts_of(state)
        for fact in now:
            first.setdefault(fact, day)
        for fact in set(first) - now:
            gone.setdefault(fact, day)
    dated = bool(first)
    final = final_state(run)
    for fact in facts_of(final):
        first.setdefault(fact, None)
    # A record version collected by the end of the fact's day makes it answerable that day.
    appeared = {}
    for row in Lake(run / RUN_ARCHIVE / "delta", {}).index():
        name = f"{row['entity']}/{row['native_id']}"
        appeared[name] = min(appeared.get(name, "9999"), row["business_date"] or "9999")
    rows = []
    for (relation, subject, obj), day in sorted(first.items(), key=lambda x: (x[1] or "", x[0])):
        ends = [subject] if relation == "decided" else [subject, obj]
        rows.append(
            dict(
                relation=relation,
                subject=subject,
                object=obj,
                date=day,
                observable=all(e in appeared for e in ends),
                observable_from=max(appeared.get(e, "9999") for e in ends) if day else None,
                **({"withdrawn": gone[relation, subject, obj]} if (relation, subject, obj) in gone else {}),
            )
        )
    from environments.norvale.native.regimes import factors

    seed = json.loads((run / "business/config.json").read_text())["seed"]
    start = date.fromisoformat(RUN_START)
    hidden = [dict(date=(start + timedelta(days=n)).isoformat(), **factors(seed, n)) for n in range(final["day"] + 1)]
    for row in hidden:
        for kind in ("demand", "supply", "cost"):
            if row[kind] > 1:
                rows.append(
                    dict(
                        relation="under_pressure",
                        subject=kind,
                        object=row["date"],
                        date=row["date"],
                        observable=True,
                        observable_from=row["date"],
                    )
                )
    folder = run / "private/reference"
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in (("facts", rows), ("hidden", hidden)):
        text = "".join(json.dumps(row) + "\n" for row in content)
        (folder / f"{name}.jsonl").write_text(text)
        (folder / f"{name}.jsonl").chmod(0o600)
    counts = {}
    for row in rows:
        c = counts.setdefault(row["relation"], {"facts": 0, "scored": 0})
        c["facts"] += 1
        c["scored"] += row["observable"]
    report = dict(dated=dated, facts=len(rows), scored=sum(r["observable"] for r in rows), relations=counts)
    (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def score(reference, answers, until=None):
    """Precision, recall and F1 per relation, over facts true by `until`. A fact from after `until` is wrong.

    The headline is the mean F1 over relations, so a relation with many easy links cannot hide a missed one.
    """
    known = {(r["relation"], r["subject"], r["object"]): r for r in reference}
    if until and any(r["date"] is None for r in reference):
        raise ValueError("This run saved no end-of-day states, so its facts have no dates to cut at")
    if until and any(a.get("date", "") > until for a in answers):
        raise ValueError("An answer is dated after the cutoff")
    wanted = {
        f
        for f, r in known.items()
        if r["observable"]
        and (not until or max(r["date"], r["observable_from"]) <= until)
        and not (r.get("withdrawn", "9999") <= (until or "9998"))
    }
    given = {(a["relation"], a["subject"], a["object"]): a for a in answers}
    # A true fact the archive cannot show yet is neither rewarded nor punished.
    ignored = {
        f for f, r in known.items() if f not in wanted and (not until or r["date"] <= until) and "withdrawn" not in r
    }
    table = {}
    for relation in sorted({f[0] for f in wanted} | {f[0] for f in given}):
        want = {f for f in wanted if f[0] == relation}
        said = {f for f in given if f[0] == relation and f not in ignored}
        if not want and not said:
            continue
        hit = want & said
        dates = [known[f]["date"] == given[f]["date"] for f in hit if given[f].get("date") and known[f]["date"]]
        table[relation] = dict(
            truth=len(want),
            answered=len(said),
            correct=len(hit),
            precision=round(len(hit) / len(said), 3) if said else 0.0,
            recall=round(len(hit) / len(want), 3) if want else None,
            f1=round(2 * len(hit) / (len(said) + len(want)), 3),
            date_accuracy=round(sum(dates) / len(dates), 3) if dates else None,
        )
    scored = [r["f1"] for name, r in table.items() if name not in HIDDEN]
    return dict(
        mean_f1=round(sum(scored) / len(scored), 3) if scored else 0.0,
        multi_hop_f1={name: table[name]["f1"] for name in MULTI_HOP if name in table},
        hidden_f1={name: table[name]["f1"] for name in HIDDEN if name in table},
        relations=table,
    )


def rows(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("build", "score"))
    p.add_argument("run", type=Path)
    p.add_argument("answers", type=Path, nargs="?")
    p.add_argument("--until", help="Business date of the snapshot the extractor was given")
    a = p.parse_args()
    if a.command == "build":
        print(json.dumps(build(a.run), indent=2))
    elif not a.answers:
        p.error("score needs an answers file")
    else:
        print(json.dumps(score(rows(a.run / "private/reference/facts.jsonl"), rows(a.answers), a.until), indent=2))


if __name__ == "__main__":
    main()
