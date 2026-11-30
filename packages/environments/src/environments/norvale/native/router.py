"""JEV routes evidence to judgment; it never selects business actions."""

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path


class ProviderUnavailable(RuntimeError):
    """The routing or judgment endpoint exhausted its transport retries."""


def provider_json(provider, request, on_attempt):
    try:
        return request_json(request, on_attempt)
    except urllib.error.HTTPError as exc:
        if exc.code not in (408, 429, 500, 502, 503, 504):
            raise
        raise ProviderUnavailable(f"{provider} unavailable (HTTP {exc.code})") from exc
    except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
        raise ProviderUnavailable(f"{provider} unavailable ({type(exc).__name__})") from exc


def route(evidence, memory, policies, on_attempt=None):
    # Routing needs effective rules and current observations, not recursive policy provenance.
    policies = [
        {
            k: p.get(k)
            for k in ["role", "effective_date", "review_date", "approval_limit", "reorder_target", "suppliers", "items"]
        }
        for p in policies
    ]
    memory = [
        {
            "as_of": m.get("as_of"),
            "action": m.get("output", {}).get("action"),
            "reason": m.get("output", {}).get("reason", "")[:240],
        }
        for m in memory[-6:]
    ]
    if not os.environ.get("TYPESAFE_API_KEY"):
        raise RuntimeError("Set TYPESAFE_API_KEY before generation")
    body = {
        "model": "jev-latest",
        "questions": {
            "judgment": {
                "type": "noul",
                "instructions": "Route this decision case: unfamiliar or exceptional cases need role judgment; cases covered by an explicit authorized policy without contradictory evidence use deterministic rules. No matching authorized policy means a new judgment case. Do not select a business action. Decisions before a policy effective date are superseded.",
                "criteria": {
                    "true": "No applicable authorized policy exists, or a specific observed fact contradicts the policy premise: quote/PO price or quantity mismatch, duplicate open order for the same items, released stock above a positive reorder target without demand justification, or another named contradiction",
                    "false": "Evidence clearly satisfies an explicit effective standing policy",
                },
            }
        },
        "state": {"evidence": evidence, "cases": memory, "policies": policies},
    }
    req = urllib.request.Request(
        "https://api.typesafe.ai/v1/systemone",
        json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    req.add_unredirected_header("Authorization", "Bearer " + os.environ["TYPESAFE_API_KEY"])
    try:
        raw = provider_json("JEV", req, on_attempt)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"JEV HTTP {exc.code}: {exc.read().decode()[:300]}; request bytes={len(req.data)}") from None
    probability = raw["answers"]["judgment"]["noul"]
    if type(probability) not in (float, int) or not 0 <= probability <= 1:
        raise ValueError("Invalid JEV probability")
    return {"judgment": probability >= 0.5, "probability": probability, "request": body, "response": raw}


ACTIONS = {
    "approve": "The evidence supports the request, no contradiction is flagged and the role may approve it",
    "request_info": "A fact needed to decide is missing, or a flagged contradiction needs an explanation",
    "reject": "The evidence shows the request should not go ahead",
    "hold": "The invoice bills more than the order or receipt supports, so payment must wait",
    "close": "The lot outcome is final and no flagged issue is still open",
    "keep_open": "The outcome is not final, or another review of this item is still open",
    "escalate": "Repeated or overdue trouble needs a decision above this role",
    "wait": "A first, short problem that is likely to clear by itself",
    "reschedule": "Other work can usefully go first while this item is short",
    "raise_design_change": "Failures repeat enough on one item that its design should change",
    "confirm": "Order and receipt records stand behind the invoice",
    "cannot_confirm": "No order or receipt record stands behind the invoice",
    "await_delivery": "An open order covers the item and is not late",
    "chase_supplier": "An open order covers the item but its delivery date has passed",
    "buy_now": "No open order covers the item",
    "investigate_cause": "Failures repeat and their common cause is not recorded yet",
    "accept_and_close": "The cause is known and dealt with, so the record may be closed",
    "no_change": "Failures are too few, or a change for this item is already in flight",
}


def choose(prompt, on_attempt=None, after=None):
    """JEV picks one listed action. It writes no text; code supplies the reason."""
    if not os.environ.get("TYPESAFE_API_KEY"):
        raise RuntimeError("Set TYPESAFE_API_KEY before generation")
    actions = [a for a in prompt.get("actions") or ("approve", "request_info", "reject")]
    body = {
        "model": "jev-latest",
        "questions": {
            "action": {
                "type": "choice",
                "instructions": prompt["question"] + " Choose what this role should do given its duty and the facts.",
                "criteria": {a: ACTIONS.get(a, a.replace("_", " ")) for a in actions},
            }
        },
        "state": {k: prompt[k] for k in ("role", "as_of", "evidence", "facts", "role_card", "policy")},
    }
    request = urllib.request.Request(
        "https://api.typesafe.ai/v1/systemone",
        json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    request.add_unredirected_header("Authorization", "Bearer " + os.environ["TYPESAFE_API_KEY"])
    raw = provider_json("JEV", request, on_attempt)
    if after:
        after(raw)  # a paid reply counts against the ceiling even when its answer is refused below
    if raw["answers"]["action"]["choice"] not in actions:
        raise ValueError("JEV chose an action that was not offered")
    return {"request": body, "response": raw, "action": raw["answers"]["action"]["choice"]}


def request_json(request, on_attempt=None, *, attempts=4):
    for attempt in range(attempts):
        if on_attempt:
            on_attempt(attempt + 1)
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                return None if getattr(response, "status", None) == 204 else json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code not in (408, 429, 500, 502, 503, 504) or attempt == attempts - 1:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == attempts - 1:
                raise
        time.sleep(2**attempt)
