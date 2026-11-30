"""Launch blockers of the 180-day run: each test fails on the code before them."""

import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from environments.norvale.integrations.company_run.behaviour_domain.test_cross_role import no_po_invoice
from environments.norvale.native import behaviour_roles as roles
from environments.norvale.native import company, judgment, router
from environments.norvale.native.long_run import SpendCeilingExceeded

from .test_behaviour_roles import Fake, finance


class Launch(TestCase):
    def engine(self):
        e = Fake()
        e.state["decisions"] = {}
        e.effective_policies = lambda role: []
        e.policy_outcome = Mock()
        for name in ("choose", "decision"):
            setattr(e, name, getattr(company.Engine, name).__get__(e))
        return e

    def test_provisioning_turns_the_roles_on(self):
        self.assertIn("NORVALE_BEHAVIOUR_ROLES", Path(__file__).with_name("provision.sh").read_text())

    def test_the_spend_ceiling_stops_the_run(self):
        e = finance()
        e.choose = Mock(side_effect=SpendCeilingExceeded("limit"))
        with self.assertRaises(SpendCeilingExceeded):
            roles.run(e)

    def test_jev_picks_the_action_and_code_words_it(self):
        e = self.engine()
        usage = {"input_tokens": 100, "output_tokens": 0}
        routed = dict(judgment=True, probability=1.0, request={}, response={"usage": usage})
        reply = {"answers": {"action": {"choice": "hold"}}, "usage": usage}
        env = dict(NORVALE_DECISION_MODEL="jev", TYPESAFE_API_KEY="k", NORVALE_JEV_USD_PER_MTOK="0.042")
        evidence = dict(facts=dict(flags=[dict(flag="billed_over_received", detail="RM billed 2, received 1")]))
        with (
            patch.dict("os.environ", env, clear=True),
            patch.object(router, "route", return_value=routed),
            patch.object(router, "provider_json", return_value=reply),
        ):
            out = e.choose("case:invoice:P:1", "CFO", evidence, "q", actions=["approve", "hold"])
        self.assertEqual(out["action"], "hold")
        self.assertIn("received 1", out["reason"])
        self.assertEqual(e.state["decisions"]["case:invoice:P:1"]["mode"], "jev")
        self.assertGreater(e.state["spend"]["usd"], 0)

    def test_a_jev_approval_over_a_flag_is_held(self):
        sent = dict(evidence={}, facts=dict(flags=[dict(flag="quote_expired", detail="old")]), role_card={})
        self.assertEqual(judgment.graded(sent, judgment.worded(sent, "approve"))["action"], "request_info")

    def test_a_routine_case_follows_its_rule(self):
        e = self.engine()
        routed = dict(judgment=False, probability=0.1)
        evidence = dict(facts=dict(flags=[]), invoice={})
        with patch.dict("os.environ", {}, clear=True), patch.object(router, "route", return_value=routed):
            out = e.choose("case:invoice:P:1", "CFO", evidence, "q", actions=["approve", "hold"])
        self.assertEqual(out["action"], "approve")

    def test_failure_window_uses_the_business_calendar(self):
        e = Fake()
        e.state["operating_lot_rejections"] = {"B": "I"}
        e.company_erp = Mock(state={"lots": {"B": {"item": "X"}}})
        qms = Mock()
        row = dict(name="N", modified="", status="Open", custom_failed_inspection="I")
        qms.list.return_value = [dict(row, name=n, creation="2026-11-27 08:45:07") for n in ("N1", "N2")]
        with patch.object(roles, "qa_actor", return_value=qms) as actor:
            (case,) = roles.design_trigger(e)
        self.assertEqual(case["record"], "X")
        self.assertEqual(actor.call_args.args[2], "reader")  # engineering reads with the read-only account

    def test_a_model_cannot_close_before_the_outcome_is_final(self):
        e = Fake()
        contract = dict(
            roles.BY_NAME["nonconformance"],
            evidence=lambda *_: {},
            facts=lambda *_: dict(flags=[dict(flag="lot_outcome_not_final", detail="")]),
            actions=dict(close=Mock(), keep_open=Mock()),
        )
        case = dict(key="k", contract="nonconformance", role="QA_MGR", record="N", context={}, status="open", opened=6)
        e.state["role_cases"] = {"k": case}
        e.choose = Mock(return_value=dict(action="close", reason="r", message="m"))
        roles.decide(e, contract, case)
        contract["actions"]["close"].assert_not_called()
        self.assertEqual(case["action"], "keep_open")

    def test_the_buyer_answers_finance_and_finance_sees_it(self):
        e = no_po_invoice()
        e.api["BUYER"] = e.api["FINANCE"]
        roles.run(e)
        (answer,) = e.cases("invoice_answer")
        self.assertEqual((answer["role"], answer["action"]), ("BUYER_CHEM", "cannot_confirm"))
        e.day += 8
        roles.run(e)
        latest = e.cases("invoice")[-1]
        seen = e.state["decisions"]["case:" + latest["key"]]["input"]["evidence"]["context"]
        self.assertIn("return it to the supplier", seen["inbox"][0]["text"])
        self.assertEqual(seen["earlier_decisions"][0]["action"], "request_info")

    def test_the_end_of_day_state_is_kept_for_grading(self):
        with TemporaryDirectory() as folder:
            e = Mock(run=Path(folder), config={"seed": 42}, state={"lots": 1}, dated=lambda n: "2027-01-01")
            company.Engine.save_truth(e, 0)
            with gzip.open(Path(folder) / "private/truth/2027-01-01.json.gz", "rt") as saved:
                self.assertEqual(json.load(saved)["state"], {"lots": 1})
