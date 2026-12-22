"""Offline lifecycle contracts against real Engine checkpoints and consumers."""

from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
from time import monotonic

import pytest
from components import catalog
from components.registry import RegistryError
from engine import Engine
from environments.consumers import managed_services, norvale
from test_engine_goals import Native

FACTORY = {
    "opening_material": 6,
    "daily_capacity": 6,
    "production_minutes": 20,
    "shifts": {"operator": [[540, 550], [560, 600]]},
}


class RoutineRouter:
    def call(self, tier, prompt, tools):
        assert tier == "jev", "These cases require routine routing only"
        return {"raw": '{"judgment": false}', "tokens": 0, "cost": 0}


class RejectProduction(Native):
    def send(self, system, retry_id, document):
        if document["kind"] == "production":
            raise RuntimeError("ERP rejected the production posting")
        return super().send(system, retry_id, document)


class QualityDesk:
    config = {}

    def handle(self, run, kind, payload):
        run.write("qms", kind, payload)


@pytest.fixture
def workspace():
    with TemporaryDirectory() as directory:
        yield Path(directory)


def start(path, consumer, *, providers=None, transport=Native):
    return Engine(
        path, consumer, seed=41, native=transport(path / "native.json"), providers=providers, monotonic=monotonic
    )


def schedule(run, kind, minute, *, event_id=None, role=None, duration=0, **payload):
    run.schedule(event_id or kind, kind, minute, role=role, duration=duration, payload=payload)


def order(run):
    schedule(run, "order", 535, role="sales", case="N-42", quantity=6, rate=25)


def production_records(run):
    order_row, production = run.export()["records"]
    assert (order_row["kind"], order_row["at"], order_row["quantity"], order_row["rate"]) == ("order", 535, 6, 25)
    assert (production["kind"], production["system"], production["case"], production["quantity"]) == (
        "production",
        "erp",
        "N-42",
        6,
    )
    assert production["order_id"] == order_row["native_id"]
    assert production["native_id"] != order_row["native_id"]
    assert (production["started_at"], production["at"]) == (540, 570)
    return order_row, production


def request(run, minute, *, event_id, amount):
    schedule(
        run,
        "approval_request",
        minute,
        event_id=event_id,
        role="manager",
        duration=10,
        case=event_id,
        amount=amount,
        quote=f"Expedite charge USD {amount}",
        open_commitments=1,
    )


def policy(limit, evidence):
    return {
        "scope": "approval_request",
        "version": 7,
        "approver": "director",
        "evidence": [evidence],
        "effective_at": 545,
        "review_at": 1440,
        "limit": limit,
    }


def test_mid_run_restart_produces_identical_records_and_history(workspace):
    continuous_path = workspace / "continuous"
    restart_path = workspace / "restart"
    continuous = start(continuous_path, norvale.Consumer(FACTORY))
    order(continuous)
    continuous.run(until=600)

    resumed = start(restart_path, norvale.Consumer(FACTORY))
    order(resumed)
    resumed.run(until=555, advance=True)
    assert [row["kind"] for row in resumed.export()["records"]] == ["order"]
    assert resumed.has_event("production:order")
    assert [(row["phase"], row["at"]) for row in resumed.history() if row["id"] == "production:order"] == [
        ("start", 540)
    ]

    # Engine closes its SQLite connections after each call. Discard the controller and transport.
    del resumed
    assert (restart_path / "engine.sqlite3").is_file()
    resumed = start(restart_path, norvale.Consumer(FACTORY))
    assert resumed.now == 555
    resumed.run(until=600)

    assert resumed.export() == continuous.export()
    assert production_records(resumed) == production_records(continuous)
    assert resumed.history() == continuous.history()
    assert [(row["phase"], row["at"]) for row in resumed.history() if row["id"] == "production:order"] == [
        ("start", 540),
        ("complete", 570),
    ]
    assert Native(restart_path / "native.json").records() == Native(continuous_path / "native.json").records()


def test_role_scoped_observation_blocks_future_and_unauthorized_records(workspace):
    run = start(workspace, QualityDesk())
    run.extend(
        "quality-desk",
        roles={
            role: {"shifts": [[540, 600]], "permissions": permissions}
            for role, permissions in {
                "analyst": ["write:qms", "observe:qms"],
                "reviewer": ["write:qms", "observe:qms"],
                "auditor": ["observe"],
                "outsider": [],
            }.items()
        },
    )
    schedule(run, "inspection", 540, role="analyst", lot="L-42")
    schedule(run, "release", 541, role="reviewer", lot="L-42", roles=["reviewer"])
    schedule(run, "lab_note", 542, role="analyst", lot="L-42", roles=["analyst"])
    run.run(until=542)

    inspection, release, lab_note = run.export()["records"]
    assert [(row["kind"], row["at"]) for row in (inspection, release, lab_note)] == [
        ("inspection", 540),
        ("release", 541),
        ("lab_note", 542),
    ]
    for role, minute, visible in [
        ("reviewer", 539, []),
        ("reviewer", 540, [inspection]),
        ("reviewer", 541, [inspection, release]),
        ("reviewer", 542, [inspection, release]),
        ("analyst", 541, [inspection]),
        ("analyst", 542, [inspection, lab_note]),
        ("auditor", 542, [inspection]),
        ("outsider", 542, []),
    ]:
        assert [row["native_id"] for row in run.observe(role, as_of=minute)] == [row["native_id"] for row in visible], (
            role,
            minute,
        )


def test_rejected_or_over_cap_action_fails_explicitly_without_silent_approval(workspace):
    approval_path = workspace / "approvals"
    run = start(approval_path, norvale.Consumer({}), providers=RoutineRouter())
    order(run)
    run.run(until=535)
    (order_row,) = run.export()["records"]
    run.register_component_state("approved_policies", [policy(100, order_row["native_id"])])
    request(run, 544, event_id="before-effective", amount=100)
    request(run, 555, event_id="within-cap", amount=100)
    request(run, 566, event_id="over-cap", amount=101)
    run.run(until=580)

    _, early, approved, deferred = run.export()["records"]
    assert (early["kind"], early["case"], early["reason"]) == ("decision_pending", "before-effective", "defer")
    assert (approved["kind"], approved["case"], approved["policy_version"]) == ("approval", "within-cap", 7)
    assert (deferred["kind"], deferred["case"], deferred["reason"]) == ("decision_pending", "over-cap", "defer")

    rejected_path = workspace / "rejected"
    run = start(rejected_path, norvale.Consumer(FACTORY), transport=RejectProduction)
    order(run)
    with pytest.raises(RuntimeError, match="ERP rejected the production posting"):
        run.run(until=600)
    run = start(rejected_path, norvale.Consumer(FACTORY))
    assert [row["kind"] for row in run.export()["records"]] == ["order"]
    assert [row["kind"] for row in Native(rejected_path / "native.json").records()] == ["order"]
    assert run.has_event("production:order")
    assert not any(row["id"] == "production:order" and row["phase"] == "complete" for row in run.history())
    run.run(until=600)
    production_records(run)
    assert [row["kind"] for row in Native(rejected_path / "native.json").records()] == ["order", "production"]


def test_counterfactual_fork_isolates_branches_and_preserves_parent(workspace):
    parent_path = workspace / "parent"

    def open_run(path):
        return start(path, norvale.Consumer({}), providers=RoutineRouter())

    parent = open_run(parent_path)
    order(parent)
    request(parent, 550, event_id="expedite", amount=150)
    parent.run(until=540, advance=True)
    parent.register_component_state("approved_policies", [])
    prefix = parent.history()
    original_export = parent.export()
    (order_row,) = original_export["records"]
    original_native = Native(parent_path / "native.json").records()
    parent_checkpoint = (parent_path / "engine.sqlite3").read_bytes()
    assert parent.has_event("expedite")

    def snapshot_external(staging, minute):
        assert minute == 540
        copy2(parent_path / "native.json", staging / "native.json")

    for name, limit in [("allow", 200), ("defer", 100)]:
        path = parent.fork(workspace / name, snapshot_external=snapshot_external)
        branch = open_run(path)
        assert branch.now == 540
        assert branch.history() == prefix
        assert branch.export() == original_export
        assert branch.has_event("expedite")
        assert Native(path / "native.json").records() == original_native
        branch.state["approved_policies"].append(policy(limit, order_row["native_id"]))
        branch.commit_component_state("approved_policies")

    allow_path, defer_path = workspace / "allow", workspace / "defer"
    allow = open_run(allow_path)
    allow.run(until=560)
    defer = open_run(defer_path)
    assert defer.history() == prefix and defer.export() == original_export and defer.has_event("expedite")
    assert Native(defer_path / "native.json").records() == original_native
    defer.run(until=560)

    for path, limit, kind, field, expected in [
        (allow_path, 200, "approval", "policy_version", 7),
        (defer_path, 100, "decision_pending", "reason", "defer"),
    ]:
        branch = open_run(path)
        assert branch.state["approved_policies"] == [policy(limit, order_row["native_id"])]
        assert branch.history()[: len(prefix)] == prefix
        assert [(row["id"], row["phase"], row["at"]) for row in branch.history()[len(prefix) :]] == [
            ("expedite", "start", 550),
            ("expedite", "complete", 560),
        ]
        prior_order, outcome = branch.export()["records"]
        assert prior_order == order_row
        assert (outcome["system"], outcome["kind"], outcome["case"], outcome["at"], outcome[field]) == (
            "erp",
            kind,
            "expedite",
            560,
            expected,
        )
        assert Native(path / "native.json").records()[0] == original_native[0]
        assert [
            {key: value for key, value in row.items() if key != "retry_id"}
            for row in Native(path / "native.json").records()
        ] == [prior_order, outcome]

    assert (parent_path / "engine.sqlite3").read_bytes() == parent_checkpoint
    assert Native(parent_path / "native.json").records() == original_native
    parent = open_run(parent_path)
    assert parent.now == 540 and parent.has_event("expedite")
    assert parent.history() == prefix and parent.export() == original_export
    assert parent.state["approved_policies"] == []


def test_same_engine_runs_manufacturing_and_managed_services_end_to_end(workspace):
    factory = start(workspace / "factory", norvale.Consumer(FACTORY))
    order(factory)
    factory.run(until=600)
    production_records(factory)

    service_path = workspace / "service"
    service = start(
        service_path,
        managed_services.Consumer(
            {
                "roles": {"account": {}, "support": {}, "finance": {}},
            }
        ),
    )
    case = {"case": "S-42"}
    issue = {**case, "ticket": "VPN-7"}
    schedule(service, "contract", 540, role="account", response_minutes=60, rate=75, currency="USD", **case)
    schedule(service, "ticket", 545, role="support", **issue)
    schedule(service, "respond", 565, role="support", **issue)
    schedule(service, "timesheet", 600, role="support", hours=2.5, approved=True, **issue)
    schedule(service, "timesheet", 610, role="support", event_id="unapproved", hours=4, approved=False, **issue)
    schedule(service, "bill_period", 660, role="finance", **case)
    schedule(service, "bill_period", 670, role="finance", event_id="rebill", **case)
    service.run(until=680, advance=True)

    assert type(factory) is type(service) is Engine
    records = service.export()["records"]
    assert [row["kind"] for row in records] == [
        "contract",
        "ticket",
        "ticket_response",
        "timesheet",
        "timesheet",
        "invoice",
    ]
    contract, ticket, response, approved, unapproved, invoice = records
    assert ticket["contract_id"] == invoice["contract_id"] == contract["native_id"]
    assert response["ticket_id"] == approved["ticket_id"] == unapproved["ticket_id"] == ticket["native_id"]
    assert approved["approved"] is True and unapproved["approved"] is False
    assert invoice["timesheet_ids"] == [approved["native_id"]]
    assert (invoice["amount"], invoice["currency"]) == (187.50, "USD")

    native = Native(service_path / "native.json")
    assert native.read("erp", invoice["native_id"])["timesheet_ids"] == [approved["native_id"]]
    assert native.read("tickets", response["native_id"])["ticket_id"] == ticket["native_id"]
    (sla,) = service.private_truth()["obligation_history"].values()
    opened, resolved = sla["entries"]
    assert (opened["action"], opened["at"], opened["due"]) == ("open", 545, 605)
    assert (resolved["action"], resolved["role"], resolved["at"]) == ("resolve", "support", 565)
    assert resolved["at"] == response["at"] < opened["due"]
    assert resolved["evidence"] == {"system": "tickets", "native_id": response["native_id"]}


def test_component_registry_rejects_invalid_manifest_and_accepts_valid_manifest():
    station = {
        "id": "filler",
        "type": "factory.workstation.v1",
        "config": {"name": "Filler", "capacity": 6},
        "state": {"available": True},
        "parameters": {},
        "policies": {},
        "relations": {},
    }
    work = {
        "id": "WO-42",
        "type": "factory.work_order.v1",
        "config": {"number": "WO-42", "quantity": 6},
        "state": {"completed": 0},
        "parameters": {},
        "policies": {},
        "relations": {"workstation": "filler"},
    }
    quality = {
        "id": "QC-42",
        "type": "factory.quality_check.v1",
        "config": {"specification": "Fill weight"},
        "state": {"passed": False},
        "parameters": {},
        "policies": {},
        "relations": {"work_order": "WO-42"},
    }
    registry = catalog.registry()
    resolved = registry.resolve(catalog.manifest([station, work, quality]))
    assert set(resolved) == {"filler", "WO-42", "QC-42"}
    work_id = resolved["QC-42"]["instance"]["relations"]["work_order"]
    station_id = resolved[work_id]["instance"]["relations"]["workstation"]
    assert resolved[station_id]["descriptor"]["type"] == "factory.workstation.v1"

    wrong_target = {**work, "relations": {"workstation": "QC-42"}}
    with pytest.raises(RegistryError, match=r"relations\.workstation: incompatible relation target type"):
        registry.resolve(catalog.manifest([station, wrong_target, quality]))

    missing_capacity = {**station, "config": {"name": "Filler"}}
    with pytest.raises(RegistryError, match=r"config\.capacity: required field"):
        registry.resolve(catalog.manifest([missing_capacity, work, quality]))
