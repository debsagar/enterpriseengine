"""Codex CLI backend for judgment.complete() and long_run.preflight() (R9, R10, R18).

Offline tests exercise the real Engine, company_state SQLite checkpoint, check_draft(),
record_spend(), and preflight(), mocking only the subprocess boundary.
Set NORVALE_LIVE_CODEX_E2E=1 to run the real end-to-end `codex exec -m gpt-6-luna` test.
"""

import json
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from environments.norvale.native import company, company_state, judgment, long_run
from environments.norvale.native.long_run import PreflightError, SpendCeilingExceeded
from environments.norvale.native.router import ProviderUnavailable

TEMPLATE = "Native purchase PUR-ORD-2027-00042 for 48 Kg SLES is due 2027-01-15."
GOOD_DRAFT = "Hi, please review PUR-ORD-2027-00042 for 48 Kg of SLES due 2027-01-15."
CODEX_ENV = {
    "NORVALE_OFFLINE": "0",
    "NORVALE_LLM_BACKEND": "codex",
    "NORVALE_MODEL": "gpt-6-luna",
    "NORVALE_COMMS_MODEL": "gpt-6-luna",
    "NORVALE_CODEX_REASONING_EFFORT": "low",
    "NORVALE_SPEND_CEILING_USD": "1",
    "NORVALE_JEV_USD_PER_MTOK": "1",
}


def persisted_engine(run_dir):
    engine = company.Engine.__new__(company.Engine)
    engine.run = Path(run_dir)
    engine.day = 1
    engine.event = "d0001:approvals"
    engine.config = dict(company.DEFAULT_CONFIG)
    engine._state = company_state.load(
        run_dir,
        {"versions": {}, "docs": {}, "completed": [], "decisions": {}, "day": 1},
    )
    engine.events_log = []
    engine.log = lambda kind, **kw: engine.events_log.append((kind, kw))
    return engine


def fake_codex_run(reply_text, *, returncode=0, stderr="", usage=None):
    calls = []

    def runner(cmd, **kwargs):
        calls.append((cmd, kwargs))
        if "-o" in cmd and returncode == 0:
            out_path = Path(cmd[cmd.index("-o") + 1])
            out_path.write_text(reply_text, encoding="utf-8")
        events = []
        if returncode == 0:
            events.append(
                json.dumps({"type": "turn.completed", "usage": usage or {"input_tokens": 120, "output_tokens": 24}})
            )
        else:
            events.append(json.dumps({"type": "error", "message": stderr or "codex failed"}))
        return subprocess.CompletedProcess(cmd, returncode, "\n".join(events) + "\n", stderr)

    runner.calls = calls
    return runner


class CodexBackendOffline(unittest.TestCase):
    def test_preflight_accepts_codex_without_openrouter_and_rejects_missing_binary(self):
        docker_calls = []

        def fake_docker(cmd, **kwargs):
            docker_calls.append(cmd[1:3])
            return subprocess.CompletedProcess(cmd, 0, "/", "")

        with (
            patch.dict(os.environ, CODEX_ENV, clear=True),
            patch.object(long_run.shutil, "which", return_value="/usr/local/bin/codex"),
            patch.object(long_run.subprocess, "run", fake_docker),
            patch.object(long_run.shutil, "disk_usage", return_value=SimpleNamespace(free=100 * 10**9)),
        ):
            long_run.preflight("/tmp/norvale-codex-preflight")
        self.assertEqual(docker_calls, [["info", "--format"], ["network", "create"], ["network", "rm"]])

        with (
            patch.dict(os.environ, CODEX_ENV, clear=True),
            patch.object(long_run.shutil, "which", return_value=None),
        ):
            with self.assertRaisesRegex(PreflightError, "codex CLI"):
                long_run.preflight("/tmp/norvale-codex-preflight")

    def test_compose_via_codex_persists_draft_records_zero_usd_and_caches_across_restart(self):
        runner = fake_codex_run(json.dumps({"body": GOOD_DRAFT}))
        with TemporaryDirectory() as run_dir:
            engine = persisted_engine(run_dir)
            with patch.dict(os.environ, CODEX_ENV, clear=True), patch.object(judgment.subprocess, "run", runner):
                body = engine.compose("po:1", "BUYER", "SCM_MGR", "Approval requested", TEMPLATE)
            self.assertEqual(body, GOOD_DRAFT)
            self.assertEqual(len(runner.calls), 1)
            cmd, _ = runner.calls[0]
            self.assertIn("--ephemeral", cmd)
            self.assertIn("--ignore-user-config", cmd)
            self.assertIn("--output-schema", cmd)
            self.assertEqual(cmd[cmd.index("-m") + 1], "gpt-6-luna")
            self.assertEqual(engine.state["spend"], {"usd": 0.0, "calls": 1, "unpriced_calls": 0})

            # Reopen from SQLite checkpoint: cached draft is reused without calling Codex again.
            reopened = persisted_engine(run_dir)
            with patch.dict(os.environ, CODEX_ENV, clear=True), patch.object(judgment.subprocess, "run", runner):
                cached = reopened.compose("po:1", "BUYER", "SCM_MGR", "Approval requested", TEMPLATE)
            self.assertEqual(cached, GOOD_DRAFT)
            self.assertEqual(len(runner.calls), 1)

    def test_compose_rejects_corrupted_record_names_and_falls_back_to_template(self):
        bad = json.dumps({"body": GOOD_DRAFT.replace("00042", "99999")})
        runner = fake_codex_run(bad)
        with TemporaryDirectory() as run_dir:
            engine = persisted_engine(run_dir)
            with patch.dict(os.environ, CODEX_ENV, clear=True), patch.object(judgment.subprocess, "run", runner):
                body = engine.compose("po:2", "BUYER", "SCM_MGR", "Approval requested", TEMPLATE)
            self.assertEqual(body, TEMPLATE)
            self.assertIn("comms_draft_rejected", [kind for kind, _ in engine.events_log])

    def test_decision_rate_limit_and_invalid_json_fail_explicitly_without_approval(self):
        rate_limited = fake_codex_run("", returncode=1, stderr="HTTP 429 rate limit exceeded")
        with TemporaryDirectory() as run_dir:
            engine = persisted_engine(run_dir)
            with patch.dict(os.environ, CODEX_ENV, clear=True), patch.object(judgment.subprocess, "run", rate_limited):
                with self.assertRaises(ProviderUnavailable):
                    engine.decision("po:3", "SCM_MGR", {}, "Approve?")
            self.assertEqual(engine.state["decisions"], {})

        bad_json = fake_codex_run("not json at all")
        with TemporaryDirectory() as run_dir:
            engine = persisted_engine(run_dir)
            with patch.dict(os.environ, CODEX_ENV, clear=True), patch.object(judgment.subprocess, "run", bad_json):
                with self.assertRaisesRegex(RuntimeError, "Invalid JSON from Codex"):
                    engine.decision("po:4", "SCM_MGR", {}, "Approve?")
            self.assertEqual(engine.state["decisions"], {})

    def test_spend_ceiling_still_blocks_codex_when_ceiling_already_reached(self):
        runner = fake_codex_run(json.dumps({"body": GOOD_DRAFT}))
        with TemporaryDirectory() as run_dir:
            engine = persisted_engine(run_dir)
            engine.state["spend"] = {"usd": 1.0, "calls": 10, "unpriced_calls": 0}
            with patch.dict(os.environ, CODEX_ENV, clear=True), patch.object(judgment.subprocess, "run", runner):
                with self.assertRaises(SpendCeilingExceeded):
                    engine.compose("po:5", "BUYER", "SCM_MGR", "Approval requested", TEMPLATE)
            self.assertEqual(runner.calls, [])


@unittest.skipUnless(os.environ.get("NORVALE_LIVE_CODEX_E2E") == "1", "Set NORVALE_LIVE_CODEX_E2E=1 for live Codex E2E")
class CodexBackendLiveE2E(unittest.TestCase):
    def test_live_gpt6_luna_compose_check_draft_and_sqlite_restart(self):
        with TemporaryDirectory() as run_dir:
            engine = persisted_engine(run_dir)
            with patch.dict(os.environ, CODEX_ENV, clear=False):
                body = engine.compose("po:live", "BUYER", "SCM_MGR", "Approval requested", TEMPLATE)

            # Must pass check_draft (preserve exact record names/numbers/dates) and not fall back to template error.
            self.assertNotIn("comms_draft_rejected", [kind for kind, _ in engine.events_log], engine.events_log)
            self.assertEqual(judgment.check_draft("Approval requested", TEMPLATE, body), body)
            self.assertEqual(engine.state["spend"]["calls"], 1)
            self.assertEqual(engine.state["spend"]["usd"], 0.0)
            self.assertEqual(engine.state["spend"]["unpriced_calls"], 0)

            responses = [kw["response"] for kind, kw in engine.events_log if kind == "model_response"]
            self.assertEqual(len(responses), 1)
            self.assertEqual(responses[0]["provider"], "codex")
            self.assertEqual(responses[0]["model"], "gpt-6-luna")
            self.assertGreater(responses[0]["usage"].get("input_tokens", 0), 0)
            self.assertGreater(responses[0]["usage"].get("output_tokens", 0), 0)

            # Restart from SQLite checkpoint: must serve cached draft with zero new calls.
            reopened = persisted_engine(run_dir)
            with patch.dict(os.environ, CODEX_ENV, clear=False):
                cached = reopened.compose("po:live", "BUYER", "SCM_MGR", "Approval requested", TEMPLATE)
            self.assertEqual(cached, body)
            self.assertEqual(reopened.state["spend"]["calls"], 1)


if __name__ == "__main__":
    unittest.main()
