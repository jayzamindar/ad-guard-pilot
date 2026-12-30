"""CLI entrypoint for Ad Guard Pilot."""

from __future__ import annotations

import argparse
import contextlib
import sqlite3
import sys
from pathlib import Path

from ad_guard_pilot.config import Settings, get_settings, validate_production_secrets

MIN_SUPPORTED_SCHEMA_VERSION = 1
EXPECTED_SCHEMA_VERSION = 1


def run_check_env(settings: Settings | None = None) -> tuple[bool, list[str]]:
    """Run fail-closed environment, secret, and schema preflight checks."""
    active = settings if settings is not None else get_settings()
    messages: list[str] = [
        f"[check-env] environment={active.environment} policy_mode={active.policy_mode} port={active.port}"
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


def main(argv: list[str] | None = None) -> int:
    """Console entrypoint for `ad-guard-pilot`."""
    parser = argparse.ArgumentParser(prog="ad-guard-pilot", description="Ad Guard Pilot CLI")
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("check-env", help="Validate runtime secrets, configuration, and DB schema version.")

    args = parser.parse_args(argv)
    if args.command == "check-env":
        passed, lines = run_check_env()
        for line in lines:
            print(line)
        return 0 if passed else 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
