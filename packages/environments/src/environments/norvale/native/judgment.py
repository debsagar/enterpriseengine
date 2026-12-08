"""What a role's decision prompt says, how a model is asked, and which answers may execute."""

import json
import os
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from environments.norvale.native import long_run
from environments.norvale.walkthrough import ROLES

ACTIONS = ("approve", "approve_with_condition", "request_info", "reject")
APPROVALS = ("approve", "approve_with_condition")
MANDATES = {
    "SCM_MGR": "Approve or reject supplier purchases and item reorder changes using observed evidence; issue scoped purchasing policies.",
    "CFO": "Review finances and revise purchasing policies; no configured spending ceiling. Approve, hold or query supplier invoices for payment.",
    "BUYER": "Observe materials, request purchases; cannot approve own purchase or book stock.",
    "IT_ADMIN": "Implement separately approved item changes after approval date.",
    "PRODUCTION": "Execute authorized operations within available stock and shift capacity.",
    "QA_MGR": "Close, keep open or escalate non-conformances once their lot has a final outcome; cannot override a QA hold.",
    "PLANNER": "Decide how to handle a shortage of released stock for planned work: wait, reschedule other work or escalate to supply chain.",
    "PROC_ENG": "Raise a design change, or make none, when non-conformances repeat on one item; cannot edit a BOM directly.",
}

CASE_INSTRUCTION = (
    "Return JSON with action, reason, message, cites. action must be one of the list in actions; nothing else is "
    "executed. reason is one or two sentences. message is one or two sentences to the colleagues affected and must "
    "name the record. cites is a list of paths into this input that the reason rests on, such as "
    "facts.flags.billed_over_received. facts holds values computed by code from the evidence; facts.flags are "
    "contradictions found by code. Do not approve over a flag unless the reason names it. Do not assume unseen "
    "facts. role_card states your duty, authority limits and escalation."
)

INSTRUCTION = (
    "Return JSON with action, reason, message, cites. action is one of: approve; approve_with_condition (approval "
    "takes effect now and condition, a string naming one concrete follow-up, is assigned as a task); request_info "
    "(nothing is approved; message asks for the missing fact); reject (the request is closed). cites is a list of "
    "paths into this input that the reason rests on, such as evidence.observations.grand_total or "
    "facts.flags.duplicate_open_order; an approval without a resolvable path is not executed. Do not assume unseen "
    "facts. Prior decisions may be mistaken: reassess using current native evidence and explicit operating "
    "policies; do not perpetuate unsupported concerns. facts holds values computed by code from the evidence; "
    "facts.flags are contradictions found by code. Do not approve over a flag unless the reason names it and cites "
    "the evidence that resolves it. role_card states your duty, authority limits and escalation; policy holds the "
    "effective standing policies. Approval is not implementation. You may propose standing_policy with "
    "effective_date, review_date, nonnegative numeric approval_limit and reorder_target, nonempty exact suppliers "
    "and items lists. Only SCM_MGR/CFO may authorize it. When the same kind of purchase will recur and the "
    "evidence supports a rule, propose one so routine cases need no further judgment. Ground all values in "
    "observed evidence; omit if insufficient."
)


def roster(role):
    rows = {r["role_id"]: r for r in ROLES}
    return rows.get({"SCM_MGR": "SC_MGR", "BUYER": "BUYER_CHEM"}.get(role, role), {})


def limits(role):
    """The written authority limits for an ERP role, from the company roster."""
    return roster(role).get("write_authority", {}).get("limits", {})


def role_card(role):
    row = roster(role)
    escalation = row.get("escalation_edge", {})
    return {
        "role": role,
        "title": row.get("title"),
        "duty": MANDATES.get(role),
        "goal": row.get("mandate"),
        "authority_limits": limits(role),
        "escalates_to": escalation.get("escalates_to"),
        "escalation_triggers": escalation.get("triggers", []),
    }


def resolves(node, path):
    """Whether a cited path names something present: dict keys, list indexes, flag or item names."""
    for part in [p for p in str(path).replace("[", ".").replace("]", "").split(".") if p]:
        if isinstance(node, dict) and part in node:
            node = node[part]
        elif isinstance(node, list):
            named = [r for r in node if isinstance(r, dict) and part in (r.get("flag"), r.get("item_code"))]
            if part.isdigit() and int(part) < len(node):
                node = node[int(part)]
            elif named:
                node = named[0]
            else:
                return False
        else:
            return False
    return True


def graded(sent, answer):
    """Hold an approval the role may not execute. Nothing is ever upgraded to an approval."""
    if answer.get("action") in ("defer", "investigate"):  # earlier wording for "not approved yet"
        answer = {**answer, "action": "request_info"}
    if answer.get("action") not in (sent.get("actions") or ACTIONS):
        raise ValueError("Invalid decision action")
    evidence = sent["evidence"]
    inner = evidence.get("observations", evidence) if isinstance(evidence, dict) else evidence
    cites = answer.get("cites") if isinstance(answer.get("cites"), list) else []
    answer["cites"] = [
        c for c in cites if str(c).strip(".[] ") and any(resolves(root, c) for root in (sent, evidence, inner))
    ]
    answer["reason"] = str(answer.get("reason") or "")
    answer["message"] = str(answer.get("message") or answer["reason"] or "No detail given.")
    if answer["action"] not in APPROVALS:
        return answer
    unnamed = [f["flag"] for f in sent["facts"]["flags"] if f["flag"] not in answer["reason"]]
    if any(f["flag"] == "over_role_approval_limit" for f in sent["facts"]["flags"]):
        why = f"Amount exceeds your approval limit; escalate to {sent['role_card']['escalates_to']}."
    elif unnamed:
        why = "The approval did not name the flag " + unnamed[0] + "."
    elif not answer["cites"]:
        why = "The approval cited no evidence present in the decision input."
    elif answer["action"] == "approve_with_condition" and not str(answer.get("condition") or "").strip():
        why = "The conditional approval named no condition."
    else:
        return answer
    return {**answer, "action": "request_info", "held_from": answer["action"], "reason": why, "message": why}


def worded(sent, action, reason=None):
    """The in-world answer for an action a decision model picked without writing text.

    An approval never names a flag here, so graded() holds every approval over a code-found contradiction.
    """
    flags = sent["facts"]["flags"]
    seen = sent["evidence"].get("observations", sent["evidence"])
    found = [f["detail"] for f in flags[:3]]
    if quote := seen.get("supplier_quote"):
        found.append(
            f"{seen.get('name')} from {seen.get('supplier')} for {seen.get('grand_total')} against quote "
            f"{quote.get('name')} for {quote.get('grand_total')}"
        )
    if change := seen.get("requested_change"):
        found.append(
            f"{change['item_code']} reorder level {change.get('current_reorder_level', 0)} to "
            f"{change['requested_reorder_level']}, {change.get('released_qty', 0)} released"
        )
    record = seen.get("record")
    if isinstance(record, dict):
        named = [record.get("name"), *record.get("orders", ()), *record.get("receipts", ())]
        named += [f"{o['name']} due {o['due']}" for o in record.get("open_orders", ())]
        found.append(", ".join(filter(None, named)))
    found = [f for f in found if f]
    reason = reason or f"{action.replace('_', ' ').capitalize()}, having checked the record."
    if found:
        reason += " " + "; ".join(found) + "."
    return dict(action=action, reason=reason, message=reason, cites=["facts.flags"])


def by_item(rows):
    """Lines summed per item, so a repeated line cannot hide from the comparison."""
    out = {}
    for r in rows or []:
        line = out.setdefault(r["item_code"], {"qty": 0, "rate": 0, "amount": 0})
        line["qty"] += r.get("qty", 0)
        line["amount"] += r.get("amount", 0)
        line["rate"] = max(line["rate"], r.get("rate", 0))
    return out


def facts(role, evidence, as_of, policies=()):
    """Values and contradictions code can check. Absent evidence produces no fact and no flag."""
    values, flags = {}, []
    seen = evidence.get("observations", evidence) if isinstance(evidence, dict) else {}

    def flag(name, detail):
        flags.append({"flag": name, "detail": detail})

    rows = seen.get("items") or []
    lines = by_item(rows)
    total = seen.get("grand_total")
    quote = seen.get("supplier_quote")
    if quote:
        quoted = by_item(quote.get("items"))
        if seen.get("supplier") != quote.get("supplier"):
            flag("quote_supplier_mismatch", f"PO {seen.get('supplier')}, quote {quote.get('supplier')}")
        if quote.get("valid_till") and quote["valid_till"] < as_of:
            flag("quote_expired", f"valid till {quote['valid_till']}, today {as_of}")
        if "items" in quote:
            deltas = []
            for code in sorted(set(lines) | set(quoted)):
                po, offer = lines.get(code), quoted.get(code)
                if po is None or offer is None:
                    flag("quote_line_mismatch", f"{code} is on the {'quote' if po is None else 'PO'} only")
                    continue
                delta = {k: round(po[k] - offer[k], 4) for k in po}
                deltas.append({"item_code": code, **delta})
                if any(delta.values()):
                    flag("quote_line_mismatch", f"{code} PO minus quote: {delta}")
            values["po_minus_quote_lines"] = deltas
        if total is not None and quote.get("grand_total") is not None:
            values["po_minus_quote_total"] = round(total - quote["grand_total"], 2)
            if values["po_minus_quote_total"]:
                flag("quote_total_mismatch", f"PO {total}, quote {quote['grand_total']}")
    for row in rows:
        if row.get("qty", 1) <= 0 or row.get("rate", 1) <= 0:
            flag("nonpositive_line", f"{row['item_code']} qty {row.get('qty')} rate {row.get('rate')}")
    if total is not None and rows and all("amount" in r for r in rows):
        summed = round(sum(r["amount"] for r in rows), 2)
        net = seen.get("net_total", total)  # grand_total also carries taxes and charges
        if abs(summed - net) > 0.01:
            flag("total_not_sum_of_lines", f"lines sum to {summed}, order net total {net}")

    usage = seen.get("observed_daily_usage") or {}
    stock = []
    for row in seen.get("coverage") or []:
        code = row["item_code"]
        released = row.get("released_raw_materials_qty", 0)
        other = row.get("open_po_qty_excluding_this", 0)
        held = row.get("quarantine_qty", 0)
        daily, target = usage.get(code, 0), row.get("reorder_target_qty", 0)
        fact = {"item_code": code, "released_qty": released, "quarantine_qty": held, "other_open_po_qty": other}
        if daily > 0:
            fact["days_of_cover_released"] = round(released / daily, 1)
            fact["days_of_cover_with_quarantine_and_open_po"] = round((released + held + other) / daily, 1)
        if target > 0:
            fact.update(reorder_target_qty=target, released_and_open_minus_target=round(released + other - target, 2))
            if released + other >= target:
                flag(
                    "stock_above_reorder_target",
                    f"{code} released {released} + other open {other} >= target {target}",
                )
        if other > 0:
            flag("duplicate_open_order", f"{code} already has {other} on other open purchase orders")
        stock.append(fact)
    if stock:
        values["stock"] = stock

    change = seen.get("requested_change")
    if change:
        code, level = change["item_code"], change["requested_reorder_level"]
        released, daily = change.get("released_qty", 0), change.get("observed_daily_usage", 0)
        current = change.get("current_reorder_level", 0)
        fact = {"released_minus_requested_level": round(released - level, 2), "level_increase": level - current}
        if daily > 0:
            fact["days_of_cover_released"] = round(released / daily, 1)
            fact["days_of_usage_in_requested_level"] = round(level / daily, 1)
        values["reorder_change"] = fact
        if released >= level:
            flag("stock_at_or_above_requested_level", f"{code} has {released} released, requested level {level}")
        if level <= current:
            flag("requested_level_not_above_current", f"{code} requested {level}, current {current}")
        if change.get("has_supplier") is False:
            flag("item_has_no_supplier", f"{code} has no approved supplier, so a reorder level orders nothing")

    balances = seen.get("native_balances") or seen.get("native_account_balances")
    if balances:
        values["ledger_sum"] = round(sum(balances.values()), 2)
        if abs(values["ledger_sum"]) > 0.01:
            flag("ledger_not_balanced", f"account balances sum to {values['ledger_sum']}, expected 0")

    if total is not None:
        limit = limits(role).get("po_approval_eur")
        if limit is not None:
            values["role_approval_limit_headroom"] = round(limit - total, 2)
            if total > limit:
                flag("over_role_approval_limit", f"grand_total {total}, {role} limit {limit}")
        scoped = [
            p["approval_limit"]
            for p in policies
            if seen.get("supplier") in p.get("suppliers", []) and lines and set(lines) <= set(p.get("items", []))
        ]
        if scoped:
            # Same selection as Engine.choose: the last policy that covers the total, else the last in scope.
            covering = [limit for limit in scoped if total <= limit]
            policy_limit = (covering or scoped)[-1]
            values["policy_approval_limit_headroom"] = round(policy_limit - total, 2)
            if total > policy_limit:
                flag(
                    "over_policy_approval_limit",
                    f"grand_total {total} exceeds the standing policy limit {policy_limit}",
                )
    flags += seen.get("facts", {}).get("flags", [])  # a role case carries its own code-computed facts
    return {**values, "flags": flags}


def prompt(role, as_of, evidence, question, policies=(), actions=None):
    return {
        **({"actions": list(actions)} if actions else {}),
        "role": role,
        "as_of": as_of,
        "question": question,
        "evidence": evidence,
        "facts": facts(role, evidence, as_of, policies),
        "role_card": role_card(role),
        "policy": {"effective_policies": list(policies)},
        "instruction": CASE_INSTRUCTION if actions else INSTRUCTION,
    }


DRAFT_SCHEMA = {
    "type": "object",
    "properties": {"body": {"type": "string"}},
    "required": ["body"],
    "additionalProperties": False,
}


def _complete_codex(content, log, *, model, before=None, after=None):
    """One JSON completion via isolated `codex exec` (read-only sandbox, ephemeral, empty workspace)."""
    from environments.norvale.native.router import ProviderUnavailable

    if before:
        before()
    effort = (os.environ.get(long_run.CODEX_REASONING) or "low").strip()
    timeout = float(os.environ.get(long_run.CODEX_TIMEOUT) or "90")
    is_draft = isinstance(content, dict) and content.get("task") == DRAFTING
    log("model_request", provider="codex", model=model, reasoning_effort=effort, input=content)
    prompt = json.dumps(content)
    if is_draft:
        prompt = (
            "Return ONLY the JSON object matching the schema. Do not include sender or recipient role codes "
            "(like BUYER, SCM_MGR, QA_MGR) or any ALL-CAPS tokens, numbers, or dates that are not already in "
            "template or subject. Keep every record name, item code, date, and number from template verbatim.\n\n"
            + prompt
        )
    else:
        prompt = (
            "Return ONLY one raw JSON object matching the instruction in the input below. "
            "Do not use shell commands or tools, and do not wrap the JSON in markdown fences.\n\n" + prompt
        )

    with tempfile.TemporaryDirectory(prefix="norvale-codex-", dir="/tmp") as tmp:
        td = Path(tmp)
        work = td / "work"
        work.mkdir()
        out_file = td / "out.json"
        cmd = [
            "codex",
            "exec",
            "--ephemeral",
            "--ignore-user-config",
            "--skip-git-repo-check",
            "-s",
            "read-only",
            "-C",
            str(work),
            "-m",
            model,
            "-c",
            f'model_reasoning_effort="{effort}"',
            "-o",
            str(out_file),
            "--json",
        ]
        if is_draft:
            schema_file = td / "schema.json"
            schema_file.write_text(json.dumps(DRAFT_SCHEMA), encoding="utf-8")
            cmd.extend(["--output-schema", str(schema_file)])
        cmd.append("-")

        log("model_http_attempt", attempt=1, provider="codex")
        try:
            res = subprocess.run(cmd, input=prompt, text=True, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            raise ProviderUnavailable(f"Codex timed out after {timeout:.0f}s") from exc
        except FileNotFoundError as exc:
            raise RuntimeError("codex CLI not found on PATH") from exc

        usage = {}
        error_messages = []
        for line in (res.stdout or "").splitlines():
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ev.get("type") == "turn.completed" and isinstance(ev.get("usage"), dict):
                usage = dict(ev["usage"])
            elif ev.get("type") in ("error", "turn.failed"):
                msg = ev.get("message") or (ev.get("error") or {}).get("message") or str(ev)
                error_messages.append(str(msg))

        text = out_file.read_text(encoding="utf-8").strip() if out_file.exists() else ""

    if res.returncode != 0:
        detail = ("; ".join(error_messages) or (res.stderr or "").strip())[-400:]
        lower = detail.lower()
        log("model_response", provider="codex", returncode=res.returncode, error=detail)
        if any(tok in lower for tok in ("rate limit", "429", "quota", "timeout", "502", "503", "504", "connection")):
            raise ProviderUnavailable(f"Codex unavailable (rc={res.returncode}): {detail}")
        raise RuntimeError(f"Codex exec failed (rc={res.returncode}): {detail}")

    # Strip accidental markdown fences on non-schema responses.
    cleaned = text
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()

    raw = {
        "provider": "codex",
        "model": model,
        "choices": [{"finish_reason": "stop" if cleaned else "empty", "message": {"content": cleaned}}],
        "usage": {**usage, "cost": 0.0},
    }
    log("model_response", response=raw)
    if after:
        after(raw)
    if not cleaned:
        raise RuntimeError("Incomplete Codex response; raw response retained for diagnosis")
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON from Codex: {exc}") from exc
    if not isinstance(parsed, dict):
        raise RuntimeError("Codex response must be a JSON object")
    return parsed


def complete(content, log, *, model=None, before=None, after=None):
    """One JSON completion with no tools. Raises without credentials; nothing is approved by default.

    before runs just ahead of the paid request (spend ceiling) and after receives the raw reply (spend record).
    """
    endpoint = None if os.environ.get("NORVALE_OFFLINE") == "1" else long_run.model_endpoint()
    if not endpoint:
        raise RuntimeError("LLM judgment requires credentials; no approval fallback")
    key, base, default = endpoint
    model = model or default
    if base == "codex://cli":
        return _complete_codex(content, log, model=model, before=before, after=after)
    if urlsplit(base).scheme != "https":
        raise RuntimeError("The model endpoint must use HTTPS so the API key is not sent in clear text")
    if before:
        before()
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": json.dumps(content)}],
        "response_format": {"type": "json_object"},
        "max_tokens": 1600,
    }
    log("model_request", model=model, input=content)
    request = urllib.request.Request(
        base + "/chat/completions", json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
    )
    request.add_unredirected_header("Authorization", "Bearer " + key)  # never forwarded on a redirect
    from environments.norvale.native.router import provider_json

    raw = provider_json("Model", request, lambda attempt: log("model_http_attempt", attempt=attempt))
    log("model_response", response=raw)
    if after:
        after(raw)
    if not raw.get("choices") or raw["choices"][0].get("finish_reason") != "stop":
        raise RuntimeError("Incomplete model response; raw response retained for diagnosis")
    return json.loads(raw["choices"][0]["message"]["content"])


DRAFTING = (
    "Rewrite template as the body of a short work email from sender to recipient. Keep every record name, item code, "
    "date and number exactly as written and add none. Add no facts, promises or decisions. Return JSON with body."
)


def names(text):
    """Record names, item codes, dates and figures: the tokens a rewording must neither drop nor invent."""
    found = re.findall(r"[+-]?[\w./-]*\d(?:[\w./-]|,(?=\d))*|\b[A-Z]{2,}(?:[-_][A-Z0-9]+)*\b", text)
    return {token.rstrip("./-").lstrip("./") for token in found}


def check_draft(subject, template, body):
    if not isinstance(body, str) or not body.strip():
        raise ValueError("Draft has no body")
    invented = names(body) - names(subject + " " + template)
    missing = names(template) - names(body)
    if invented or missing:
        raise ValueError(f"Draft invented {sorted(invented)} and dropped {sorted(missing)}")
    return body.strip()
