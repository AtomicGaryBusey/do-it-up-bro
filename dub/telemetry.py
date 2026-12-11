"""Validate optional provider result metadata; never infer usage or task correctness.

Contracts: Claude Agent SDK ResultMessage; Grok 1.0.34 shipped headless guide.
See docs/research/result-contracts.md. Unknown/new formats remain unknown.
"""

import json
import math
import re

from .security import redact

TOKEN_FIELDS = {
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
    "reasoning_tokens",
    "total_tokens",
}
MODEL_FIELDS = {
    "inputTokens",
    "outputTokens",
    "cacheReadInputTokens",
    "cacheCreationInputTokens",
    "modelCalls",
    "webSearchRequests",
}


def _number(value):
    return type(value) in (int, float) and 0 <= value <= 10**18 and math.isfinite(value)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _counts(value, fields):
    if not isinstance(value, dict):
        return {}
    return {k: v for k, v in value.items() if k in fields and type(v) is int and _number(v)}


_MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,159}")


def _parse_muse(stdout: str) -> dict:
    """Muse `exec --json`: JSONL envelopes. Only run.usage and run.terminal.* are read.

    Verified against muse 1.4.28 echo output. Terminal states other than
    "completed" are reported as failures; unknown shapes stay unknown.
    """
    result = dict(
        model_observed=None, effort_observed=None, usage_if_exposed=None, failure_reason=None
    )
    usage_payload = None
    terminal = None
    for line in stdout.splitlines():
        if not line.startswith("{"):
            continue
        try:
            record = json.loads(line, object_pairs_hook=_unique)
        except (ValueError, RecursionError):
            continue
        if not isinstance(record, dict) or not isinstance(record.get("payload"), dict):
            continue
        kind = record.get("payload_type")
        if kind == "run.usage":
            usage_payload = record["payload"]
        elif isinstance(kind, str) and kind.startswith("run.terminal"):
            terminal = record["payload"]
    if terminal is not None:
        state = terminal.get("terminal")
        if isinstance(state, str) and state != "completed":
            safe = state if re.fullmatch(r"[a-z_.-]{1,40}", state) else "unrecognized"
            result["failure_reason"] = "Muse run ended: " + safe
    if usage_payload is None:
        return result
    observed = {}
    totals = {}
    models = {}
    rows = usage_payload.get("models")
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        counts = {
            out: row[src]
            for src, out in (
                ("input_tokens", "input_tokens"),
                ("output_tokens", "output_tokens"),
                ("cached_tokens", "cache_read_input_tokens"),
                ("reasoning_tokens", "reasoning_tokens"),
            )
            if type(row.get(src)) is int and _number(row[src])
        }
        for key, value in counts.items():
            totals[key] = totals.get(key, 0) + value
        name = row.get("model")
        if isinstance(name, str) and _MODEL_ID.fullmatch(name) and len(models) < 32:
            models[name] = {"modelCalls": row["calls"]} if type(row.get("calls")) is int else {}
    # An all-zero total (e.g. the echo provider) is not evidence of usage.
    if any(totals.values()):
        observed["usage"] = totals
    for key in ("calls", "failed_calls"):
        if type(usage_payload.get(key)) is int and _number(usage_payload[key]):
            observed[key] = usage_payload[key]
    if models:
        result["model_observed"] = redact(",".join(sorted(models)))
    if observed:
        result["usage_if_exposed"] = redact(json.dumps(observed, sort_keys=True, allow_nan=False))
    return result


def _parse_vibe_export(text: str) -> dict:
    """Vibe `--output-dir` export.json (schema_version 1; vibe/app_server/run_export.py).

    Stdout shape is compiled into Vibe and unverified, so only the export is read.
    Any outcome other than "finished" is a failure.
    """
    result = dict(
        model_observed=None, effort_observed=None, usage_if_exposed=None, failure_reason=None
    )
    if len(text) > 1_048_576:
        return result
    try:
        payload = json.loads(text, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return result
    if (
        not isinstance(payload, dict)
        or type(payload.get("schema_version")) is not int
        or payload["schema_version"] != 1
    ):
        return result
    outcome = payload.get("outcome")
    if isinstance(outcome, str) and outcome != "finished":
        safe = outcome if re.fullmatch(r"[a-z_]{1,40}", outcome) else "unrecognized"
        result["failure_reason"] = "Vibe run ended: " + safe
    observed = {}
    usage = payload.get("usage")
    if isinstance(usage, dict):
        counts = {
            out: usage[src]
            for src, out in (
                ("input_tokens", "input_tokens"),
                ("output_tokens", "output_tokens"),
                ("cached_input_tokens", "cache_read_input_tokens"),
                ("total_tokens", "total_tokens"),
            )
            if type(usage.get(src)) is int and _number(usage[src])
        }
        if any(counts.values()):
            observed["usage"] = counts
    if _number(payload.get("cost_usd")):
        observed["total_cost_usd"] = payload["cost_usd"]
    if type(payload.get("steps")) is int and _number(payload["steps"]):
        observed["num_turns"] = payload["steps"]
    if type(payload.get("exit_code")) is int and 0 <= payload["exit_code"] <= 255:
        observed["exit_code"] = payload["exit_code"]
    subagents = payload.get("subagents")
    if isinstance(subagents, list) and subagents:
        # Subagents are not expected for the read-only worker; surface any that ran.
        observed["subagent_count"] = len(subagents)
    config = payload.get("config")
    alias = config.get("active_model") if isinstance(config, dict) else None
    if isinstance(alias, str) and _MODEL_ID.fullmatch(alias):
        # A configured alias, as resolved by Vibe; not a raw vendor model id.
        result["model_observed"] = redact(alias)
    if observed:
        result["usage_if_exposed"] = redact(json.dumps(observed, sort_keys=True, allow_nan=False))
    return result


def parse_result(provider: str, stdout: str, export: str | None = None) -> dict:
    """Return ledger-ready metadata; never retain arbitrary payloads or denial inputs."""
    result = dict(
        model_observed=None, effort_observed=None, usage_if_exposed=None, failure_reason=None
    )
    if provider not in {"claude", "grok", "muse", "vibe"} or len(stdout) > 1_048_576:
        return result
    if provider == "muse":
        return _parse_muse(stdout)
    if provider == "vibe":
        return _parse_vibe_export(export) if export else result
    try:
        payload = json.loads(stdout, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return result
    if not isinstance(payload, dict):
        return result
    if provider == "claude":
        if payload.get("type") != "result":
            return result
        subtype = payload.get("subtype")
        if payload.get("is_error") is True or (isinstance(subtype, str) and subtype != "success"):
            known = {
                "error_during_execution",
                "error_max_turns",
                "error_max_budget_usd",
                "error_max_structured_output_retries",
            }
            result["failure_reason"] = (
                f"Claude result: {subtype}"
                if isinstance(subtype, str) and subtype in known
                else "Claude result reported an error"
            )
        if payload.get("terminal_reason") in ("aborted_streaming", "aborted_tools"):
            result["failure_reason"] = "Claude result was aborted"
    else:
        if payload.get("type") == "error":
            result["failure_reason"] = "Grok result reported an error"
        elif not isinstance(payload.get("sessionId"), str) or not isinstance(
            payload.get("stopReason"), str
        ):
            return result
        elif payload["stopReason"] in {"max_tokens", "max_turns", "cancelled", "refusal"}:
            result["failure_reason"] = "Grok result stopped: " + payload["stopReason"]
        # Missing means no incomplete marker. Any non-false marker is suspect,
        # including malformed strings masquerading as booleans.
        if (
            payload.get("usage_is_incomplete", False) is not False
            or payload.get("cost_is_partial", False) is not False
        ):
            return result
    observed = {}
    usage = _counts(payload.get("usage"), TOKEN_FIELDS)
    if usage:
        observed["usage"] = usage
    for key in ("num_turns", "duration_ms", "duration_api_ms", "total_cost_usd_ticks"):
        value = payload.get(key)
        if type(value) is int and _number(value):
            observed[key] = value
    if _number(payload.get("total_cost_usd")):
        observed["total_cost_usd"] = payload["total_cost_usd"]
    denials = payload.get("permission_denials")
    if provider == "claude" and isinstance(denials, list):
        observed["permission_denial_count"] = len(denials)
    models = payload.get("modelUsage")
    if isinstance(models, dict) and 0 < len(models) <= 32:
        valid_models = {}
        for key, value in models.items():
            if (
                not isinstance(key, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,159}", key)
                or not isinstance(value, dict)
            ):
                continue
            counts = _counts(value, MODEL_FIELDS)
            if _number(value.get("costUSD")):
                counts["costUSD"] = value["costUSD"]
            # Empty/unrecognized rows are not evidence of model execution.
            if counts:
                valid_models[key] = counts
        if valid_models:
            result["model_observed"] = redact(",".join(sorted(valid_models)))
            observed["modelUsage"] = valid_models
    if observed:
        result["usage_if_exposed"] = redact(json.dumps(observed, sort_keys=True, allow_nan=False))
    return result
