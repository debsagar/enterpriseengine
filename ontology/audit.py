"""Validate the Maker output against source declarations, optionally checking historical links."""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
sys.path[:0] = [str(ROOT.parent / "packages" / k / "src") for k in ("engine", "components", "environments")]
from environments.norvale.integrations.lake.boundary import CHILD, CHILD_FOR, FIELDS  # noqa: E402
from environments.norvale.integrations.lake.flows import FLOWS  # noqa: E402

# Cited source paths are relative to environments/norvale at c0fe189.
COMPANY = "native/company.py:"
ERP = "native/company_erp.py:"
QMS = "integrations/qms/disposition_history.py:48-63"
SOURCES = {
    "quotations": COMPANY + "2024-2034",
    "purchaseOrders": COMPANY + "2046-2055",
    "receipts": ERP + "127-141",
    "salesOrders": COMPANY + "1756",
    "billsOfMaterials": COMPANY + "462-465",
    "productionOrders": ERP + "1354",
    "workOrders": ERP + "1355",
    "fulfillmentOrders": ERP + "1364",
    "movements": ERP + "1601",
    "recipeMovements": ERP + "1602",
    "batches": ERP + "357",
    "inspections": "integrations/company_run/authority.py:171-195",
    "itemInspections": "integrations/company_run/authority.py:187-195",
    **dict.fromkeys(("dispositions", "inputDecisions", "outputDecisions", "itemDecisions"), QMS),
    **dict.fromkeys(("orderLines", "orderedLines", "receiptLines", "receivedLines", "fulfillments"), ERP + "140-160"),
}
LINES = {"Purchase Order Line": "Purchase Order", "Purchase Receipt Line": "Purchase Receipt"}


def native(key):
    return re.sub(r"(?<!^)[A-Z]", lambda m: "_" + m[0].lower(), key)


def compile_graph(model):
    nodes = {}
    for key, wrapped in model["objectTypes"].items():
        obj = wrapped["objectType"]
        label = obj["displayMetadata"]["displayName"]
        if label in LINES:
            assert "items" in CHILD_FOR[LINES[label]]
            allowed = set(CHILD["items"]) | {"parent_name"}
        else:
            allowed = set(FIELDS[label])
        props = {native(k): v["type"]["type"] for k, v in obj["propertyTypes"].items()}
        assert obj["primaryKeys"] == ["name"] and set(props) <= allowed, (label, set(props) - allowed)
        nodes[key] = dict(label=label, description=obj["displayMetadata"]["description"], fields=props)
    edges = []
    for wrapped in model["linkTypes"].values():
        rel = wrapped["linkType"]["definition"]["oneToMany"]
        inv = rel["oneToManyLinkMetadata"]["apiName"]
        [mapping] = rel["oneSidePrimaryKeyToManySidePropertyMapping"]
        target, source = mapping["from"]["object"], mapping["to"]["object"]
        field = native(mapping["to"]["apiName"])
        assert (
            mapping["from"]["apiName"] == "name" and nodes[source]["fields"][field] == nodes[target]["fields"]["name"]
        )
        edges.append(
            dict(
                source=source,
                target=target,
                field=field,
                verb=rel["manyToOneLinkMetadata"]["apiName"],
                inverse=inv,
                evidence=SOURCES[inv],
            )
        )
    assert {e["inverse"] for e in edges} == set(SOURCES) and len(edges) == len(SOURCES)
    return dict(
        nodes=nodes, edges=edges, unmodeled=sorted(set().union(*FLOWS.values()) - {v["label"] for v in nodes.values()})
    )


def check_history(graph, path):
    # Aggregate only. Never send rows, IDs, or historical counts into the reference builder.
    import pyarrow.dataset as ds
    from deltalake import DeltaTable

    table = DeltaTable(str(path))
    dataset = table.to_pyarrow_dataset()
    keys = defaultdict(set)
    sites = defaultdict(set)
    refs = defaultdict(set)
    labels = {v["label"]: k for k, v in graph["nodes"].items()}

    def observe(name, row, site):
        if row.get("source_absent"):
            return
        key = labels[name]
        keys[key].add(row["name"])
        sites[key].add(site)
        for edge in graph["edges"]:
            if edge["source"] == key and row.get(edge["field"]):
                refs[edge["inverse"]].add(row[edge["field"]])

    for batch in dataset.to_batches(
        columns=["entity", "source", "payload"], filter=ds.field("entity").isin(list(labels)), use_threads=False
    ):
        for rec in batch.to_pylist():
            name, site = rec["entity"], rec["source"]
            row = json.loads(rec["payload"])
            observe(name, row, site)
            if name + " Line" in LINES:
                for child in row.get("items", []):
                    observe(name + " Line", dict(child, parent_name=row["name"]), site)
    result = {}
    for edge in graph["edges"]:
        name = edge["inverse"]
        values = refs[name]
        result[name] = dict(
            distinct=len(values),
            unresolved=len(values - keys[edge["target"]]),
            ambiguous_site=any(len(sites[edge[k]]) > 1 for k in ("source", "target")),
        )
    return dict(version=table.version(), links=result)


if __name__ == "__main__":
    graph = compile_graph(json.loads((BUILD / "ontology.json").read_text())["ontology"])
    (BUILD / "graph.json").write_text(json.dumps(graph, indent=2) + "\n")
    template = (ROOT / "explorer.html").read_text()
    (BUILD / "explorer.html").write_text(template.replace("/*GRAPH*/", json.dumps(graph).replace("<", r"\u003c")))
    print(len(graph["nodes"]), len(graph["edges"]), sum(len(v["fields"]) for v in graph["nodes"].values()))
    if len(sys.argv) > 1:
        report = check_history(graph, Path(sys.argv[1]))
        (BUILD / "history.json").write_text(json.dumps(report, indent=2) + "\n")
        print(report)
