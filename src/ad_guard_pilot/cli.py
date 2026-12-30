"""CLI entrypoint for Ad Guard Pilot."""

from __future__ import annotations

import argparse
import contextlib
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

from ad_guard_pilot.config import Settings, get_settings, validate_production_secrets
from ad_guard_pilot.guardrails.cedar import CedarEvaluator
from ad_guard_pilot.models.actions import ActionType

MIN_SUPPORTED_SCHEMA_VERSION = 1
EXPECTED_SCHEMA_VERSION = 2


def run_check_env(settings: Settings | None = None) -> tuple[bool, list[str]]:
    """Run fail-closed environment, secret, and schema preflight checks."""
    active = settings if settings is not None else get_settings()
    messages: list[str] = [
        f"[check-env] environment={active.environment} policy_mode={active.policy_mode} "
        f"shadow_mode={active.shadow_mode} port={active.port}"
    ]
    ok = True

    prod_errors = validate_production_secrets(active)
    if prod_errors:
        ok = False
        for err in prod_errors:
            messages.append(f"[check-env] FAIL: {err}")

    if active.plan_signing_secret_previous is not None:
        prev_val = active.plan_signing_secret_previous.get_secret_value().strip()
        curr_val = (
            active.plan_signing_secret.get_secret_value().strip() if active.plan_signing_secret is not None else ""
        )
        if prev_val and prev_val == curr_val:
            ok = False
            messages.append("[check-env] FAIL: PLAN_SIGNING_SECRET_PREVIOUS must differ from PLAN_SIGNING_SECRET")
        elif prev_val:
            messages.append(
                "[check-env] WARN: PLAN_SIGNING_SECRET_PREVIOUS is set; "
                f"retire after {active.plan_signing_rotation_max_age_hours}h rotation window"
            )

    db_path: Path = active.ledger_db_path
    if db_path.exists():
        try:
            with contextlib.closing(sqlite3.connect(str(db_path))) as conn:
                user_version = int(conn.execute("PRAGMA user_version;").fetchone()[0])
            if user_version == 0:
                messages.append("[check-env] DB: user_version=0 (uninitialized/needs migration)")
            elif MIN_SUPPORTED_SCHEMA_VERSION <= user_version <= EXPECTED_SCHEMA_VERSION:
                messages.append(f"[check-env] DB: OK (user_version={user_version})")
            else:
                ok = False
                messages.append(
                    f"[check-env] FAIL: unsupported DB user_version={user_version} (expected <= {EXPECTED_SCHEMA_VERSION})"
                )
        except sqlite3.Error as exc:
            ok = False
            messages.append(f"[check-env] FAIL: SQLite connectivity error: {exc}")
    else:
        messages.append(f"[check-env] DB: {db_path} not yet created (user_version=0)")

    messages.append("[check-env] PASS" if ok else "[check-env] FAIL")
    return ok, messages


def run_replay_policy(
    *,
    policy_file: Path,
    db_path: Path | None = None,
) -> tuple[bool, list[str], dict[str, Any]]:
    """Evaluate historical decision_ledger rows read-only (mode=ro) against a candidate Cedar policy."""
    target_db = db_path if db_path is not None else get_settings().ledger_db_path
    if not target_db.exists():
        return False, [f"[replay-policy] FAIL: ledger DB not found: {target_db}"], {}

    try:
        evaluator = CedarEvaluator(policy_path=policy_file)
    except (FileNotFoundError, OSError) as exc:
        return False, [f"[replay-policy] FAIL: {exc}"], {}

    uri = f"{target_db.resolve().as_uri()}?mode=ro"
    total_rows = 0
    evaluated_rows = 0
    allowed_count = 0
    denied_count = 0
    drift_count = 0
    drifts: list[dict[str, Any]] = []

    try:
        with contextlib.closing(sqlite3.connect(uri, uri=True, timeout=5.0)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT seq, plan_id, tenant_id, canonical_payload, created_at_ms FROM decision_ledger ORDER BY seq ASC"
            ).fetchall()
    except sqlite3.Error as exc:
        return False, [f"[replay-policy] FAIL: read-only ledger query error: {exc}"], {}

    for row in rows:
        total_rows += 1
        try:
            payload = json.loads(str(row["canonical_payload"]))
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, dict):
            continue

        raw_action = payload.get("action_type")
        if not isinstance(raw_action, str):
            continue
        try:
            action_type = ActionType(raw_action)
        except ValueError:
            continue

        tenant_id = str(row["tenant_id"])
        principal_role = str(payload.get("principal_role", "analyst"))
        raw_tenants = payload.get("principal_tenants")
        if isinstance(raw_tenants, list) and raw_tenants:
            principal_tenants = tuple(str(t) for t in raw_tenants)
        else:
            principal_tenants = (tenant_id,)
        risk_tier = int(payload.get("risk_tier", 1))
        hitl_approved = bool(payload.get("hitl_approved", False))
        expected_hash = payload.get("policy_version_hash")
        previous_decision = str(payload.get("cedar_decision", "UNKNOWN"))

        decision = evaluator.evaluate(
            principal_role=principal_role,
            principal_tenants=principal_tenants,
            target_tenant_id=tenant_id,
            action_type=action_type,
            risk_tier=risk_tier,
            hitl_approved=hitl_approved,
            expected_policy_hash=str(expected_hash) if expected_hash is not None else None,
        )
        evaluated_rows += 1
        if decision.allowed:
            allowed_count += 1
        else:
            denied_count += 1

        if previous_decision in {"ALLOW", "DENY"} and previous_decision != decision.decision:
            drift_count += 1
            drifts.append(
                {
                    "seq": int(row["seq"]),
                    "plan_id": str(row["plan_id"]),
                    "tenant_id": tenant_id,
                    "previous": previous_decision,
                    "candidate": decision.decision,
                    "policy_id": decision.policy_id,
                }
            )

    summary: dict[str, Any] = {
        "policy_file": str(policy_file),
        "policy_version_hash": evaluator.policy_version_hash,
        "db_path": str(target_db),
        "read_only_mode": "ro",
        "total_rows": total_rows,
        "evaluated_rows": evaluated_rows,
        "allowed": allowed_count,
        "denied": denied_count,
        "drift_count": drift_count,
        "drifts": drifts,
    }
    lines = [
        f"[replay-policy] policy_hash={evaluator.policy_version_hash[:16]} mode=ro db={target_db}",
        f"[replay-policy] total={total_rows} evaluated={evaluated_rows} allow={allowed_count} "
        f"deny={denied_count} drift={drift_count}",
        "[replay-policy] PASS",
    ]
    return True, lines, summary


def main(argv: list[str] | None = None) -> int:
    """Console entrypoint for `ad-guard-pilot`."""
    parser = argparse.ArgumentParser(prog="ad-guard-pilot", description="Ad Guard Pilot CLI")
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("check-env", help="Validate runtime secrets, configuration, and DB schema version.")
    replay_parser = subparsers.add_parser(
        "replay-policy",
        help="Evaluate historical decision_ledger rows read-only (mode=ro) against a Cedar policy file.",
    )
    replay_parser.add_argument(
        "--policy-file",
        type=Path,
        default=Path("policies/ad_guard.cedar"),
        help="Path to candidate .cedar policy file.",
    )
    replay_parser.add_argument(
        "--db-path",
        type=Path,
        default=None,
        help="Path to SQLite decision_ledger DB (defaults to LEDGER_DB_PATH).",
    )
    replay_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON summary.",
    )
    for cmd_name in ("run-mcp", "serve"):
        mcp_parser = subparsers.add_parser(cmd_name, help="Launch MCP server (SSE or STDIO).")
        mcp_parser.add_argument("--transport", choices=("sse", "stdio"), default="sse")
        mcp_parser.add_argument("--host", default="127.0.0.1")
        mcp_parser.add_argument("--port", type=int, default=8080)

    args = parser.parse_args(argv)
    if args.command == "check-env":
        passed, lines = run_check_env()
        for line in lines:
            print(line)
        return 0 if passed else 1
    if args.command == "replay-policy":
        passed, lines, summary = run_replay_policy(policy_file=args.policy_file, db_path=args.db_path)
        if args.json and summary:
            print(json.dumps(summary, sort_keys=True))
        else:
            for line in lines:
                print(line)
        return 0 if passed else 1
    if args.command in {"run-mcp", "serve"}:
        if args.transport == "stdio":
            from ad_guard_pilot.ledger.store import LedgerStore, PrincipalRecord
            from ad_guard_pilot.mcp.server_stdio import MCPDispatcher, serve_stdio

            settings = get_settings()
            ledger = LedgerStore(settings.ledger_db_path)
            dispatcher = MCPDispatcher(ledger_store=ledger, gateway_role="read-gateway")
            principal = PrincipalRecord(
                principal_id="stdio-local",
                tenant_id="default",
                role="analyst",
                is_active=True,
                expires_at_ms=None,
                created_at_ms=0,
            )
            serve_stdio(dispatcher=dispatcher, principal=principal)
            return 0
        import uvicorn

        uvicorn.run(
            "ad_guard_pilot.mcp.server_sse:create_default_app",
            factory=True,
            host=args.host,
            port=args.port,
        )
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
